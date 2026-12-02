"""Generate or edit images through MidCode using the Python standard library."""

import argparse
import base64
import binascii
import http.client
import json
import math
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid


BASE_URL = 'https://midcode.cc/v1'
DEFAULT_MODEL = 'gpt-image-2.6-sunburst'
DEFAULT_OUTPUT = Path('output/imagegen/output')
USER_AGENT = 'midcode-imagegen/1.0'
INPUT_LIMIT = 50 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['generate', 'edit'], nargs='?', default='generate')
    prompt = parser.add_mutually_exclusive_group(required=True)
    prompt.add_argument('--prompt')
    prompt.add_argument('--prompt-file', type=Path, help='UTF-8 text file')
    parser.add_argument('--model', default=DEFAULT_MODEL, help=f'default: {DEFAULT_MODEL}')
    parser.add_argument('--size', default='auto', help='auto or WIDTHxHEIGHT, e.g. 1024x1536')
    parser.add_argument('--quality', choices=['auto', 'low', 'medium', 'high', 'xhigh', 'max'], default='auto')
    parser.add_argument('--background', choices=['auto', 'opaque', 'transparent'], default='auto')
    parser.add_argument('--output-format', choices=['png', 'jpeg', 'webp', 'gif'], default='png')
    parser.add_argument('--output-compression', type=int, help='0..100 for JPEG or WebP')
    parser.add_argument('--frame-count', type=int, help='2..16 frames for GIF output')
    parser.add_argument('--frame-duration-ms', type=int, help='delay per GIF frame in milliseconds')
    parser.add_argument('--n', type=int, default=1, help='number of images, default: 1')
    parser.add_argument('--image', type=Path, action='append', default=[],
                        help='local PNG, JPEG, WebP, or GIF reference, repeat for more')
    parser.add_argument('--mask', type=Path, help='PNG alpha mask for the first reference image')
    parser.add_argument('--auth', choices=['bearer', 'x-api-key'], default='bearer')
    parser.add_argument('--timeout', type=float, default=600, help='network timeout in seconds, default: 600')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--out', type=Path, help='output file, default: output/imagegen/output.png')
    output.add_argument('--out-dir', '--output-dir', type=Path,
                        help='write image_1.<ext>, image_2.<ext>, ... here')
    parser.add_argument('--force', action='store_true', help='overwrite existing output files')
    parser.add_argument('--dry-run', action='store_true', help='validate locally without a key or network request')
    return parser.parse_args(argv)


def image_format(content):
    if content.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png', 'image/png'
    if content.startswith(b'\xff\xd8\xff'):
        return 'jpeg', 'image/jpeg'
    if content.startswith(b'RIFF') and content[8:12] == b'WEBP':
        return 'webp', 'image/webp'
    if content.startswith((b'GIF87a', b'GIF89a')):
        return 'gif', 'image/gif'
    raise ValueError('Expected PNG, JPEG, WebP, or GIF image data.')


def build_payload(args):
    prompt = args.prompt_file.read_text(encoding='utf-8-sig') if args.prompt_file else args.prompt
    if not prompt.strip():
        raise ValueError('Provide a nonempty prompt.')
    if args.size != 'auto' and not re.fullmatch(r'[1-9][0-9]*x[1-9][0-9]*', args.size):
        raise ValueError('Size must be auto or WIDTHxHEIGHT.')
    if not 1 <= args.n <= 10 or not math.isfinite(args.timeout) or args.timeout <= 0:
        raise ValueError('Use an image count from 1 to 10 and a positive finite timeout.')
    if args.background == 'transparent' and args.output_format == 'jpeg':
        raise ValueError('Transparent background requires PNG or WebP.')
    if args.mode == 'edit' and not args.image:
        raise ValueError('Edit requires at least one --image.')
    if args.mode == 'generate' and (args.image or args.mask):
        raise ValueError('Use edit to supply reference images or a mask.')
    payload = dict(
        model=args.model, prompt=prompt, n=args.n, size=args.size,
        quality=args.quality, background=args.background, output_format=args.output_format,
    )
    if args.output_compression is not None:
        if args.output_format not in ('jpeg', 'webp') or not 0 <= args.output_compression <= 100:
            raise ValueError('Compression requires JPEG or WebP and a value from 0 to 100.')
        payload['output_compression'] = args.output_compression
    if args.frame_count is not None or args.frame_duration_ms is not None:
        if args.output_format != 'gif':
            raise ValueError('Frame options require --output-format gif.')
        if args.frame_count is not None:
            if not 2 <= args.frame_count <= 16:
                raise ValueError('GIF frame count must be between 2 and 16.')
            payload['frame_count'] = args.frame_count
        if args.frame_duration_ms is not None:
            if args.frame_duration_ms <= 0:
                raise ValueError('GIF frame duration must be positive.')
            payload['frame_duration_ms'] = args.frame_duration_ms
    return payload


def multipart(payload, images, mask):
    boundary = 'image-' + uuid.uuid4().hex
    chunks = []
    for name, value in payload.items():
        header = f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
        chunks.append(f'{header}{value}\r\n'.encode('utf-8'))

    image_field = 'image' if len(images) == 1 else 'image[]'
    files = [(image_field, path) for path in images]
    if mask is not None:
        files.append(('mask', mask))
    for index, (name, path) in enumerate(files):
        with path.open('rb') as stream:
            content = stream.read(INPUT_LIMIT)
        if len(content) >= INPUT_LIMIT:
            raise ValueError('Each reference image or mask must be smaller than 50 MiB.')
        extension, mime = image_format(content)
        if name == 'mask' and extension != 'png':
            raise ValueError('The mask must be a PNG.')
        header = (
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="{name}"; filename="input-{index}.{extension}"\r\n'
            f'Content-Type: {mime}\r\n\r\n'
        )
        chunks.extend([header.encode('ascii'), content, b'\r\n'])
    chunks.append(f'--{boundary}--\r\n'.encode('ascii'))
    return b''.join(chunks), f'multipart/form-data; boundary={boundary}'


def image_data(opener, item, timeout):
    if not isinstance(item, dict):
        raise ValueError('Invalid image in the API response.')
    if isinstance(item.get('b64_json'), str) and item['b64_json']:
        try:
            return base64.b64decode(item['b64_json'], validate=True)
        except (binascii.Error, ValueError):
            raise ValueError('Invalid base64 image in the API response.') from None
    url = item.get('url')
    if isinstance(url, str) and url:
        try:
            parts = urllib.parse.urlsplit(url)
        except ValueError:
            raise ValueError('Invalid image download URL.') from None
        if parts.scheme != 'https' or not parts.hostname or parts.username is not None:
            raise ValueError('Expected an HTTPS image URL without credentials.')
        # The image host receives only the download request, without the API key.
        request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with opener.open(request, timeout=timeout) as response:
            return response.read()
    raise ValueError('Expected an image URL or base64 image in the API response.')


def request_id(headers, key):
    value = headers.get('x-request-id', '') if headers else ''
    if key not in value and re.fullmatch(r'[A-Za-z0-9_.:-]{1,200}', value):
        return value
    return None


def output_paths(args):
    extension = '.' + args.output_format
    out = args.out or DEFAULT_OUTPUT
    directory = args.out_dir or (out if args.out and out.is_dir() else None)
    if directory is not None:
        return [directory / f'image_{index}{extension}' for index in range(1, args.n + 1)]
    if not out.suffix:
        out = out.with_suffix(extension)
    elif out.suffix.lower() != extension and not (extension == '.jpeg' and out.suffix.lower() == '.jpg'):
        raise ValueError(f'Output extension {out.suffix} does not match --output-format {args.output_format}.')
    if args.n == 1:
        return [out]
    return [out.with_name(f'{out.stem}-{index}{out.suffix}') for index in range(1, args.n + 1)]


def write_atomic(path, content):
    temp = path.with_name(f'.{uuid.uuid4().hex}.tmp')
    try:
        temp.write_bytes(content)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def write_record(path, record):
    write_atomic(path, json.dumps(record, indent=2).encode('utf-8'))


def save_image(path, content, force):
    if force:
        write_atomic(path, content)
        return
    stream = path.open('xb')
    try:
        with stream:
            stream.write(content)
    except OSError:
        path.unlink(missing_ok=True)
        raise


def main(argv=None):
    args = parse_args(argv)
    payload = build_payload(args)
    outputs = output_paths(args)
    if args.mode == 'edit':
        endpoint = '/images/edits'
        body, content_type = multipart(payload, args.image, args.mask)
    else:
        endpoint = '/images/generations'
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        content_type = 'application/json'

    record = {name: value for name, value in payload.items() if name != 'prompt'}
    record.update(endpoint=endpoint, reference_count=len(args.image), mask=args.mask is not None)
    if args.dry_run:
        record['outputs'] = [str(path) for path in outputs]
        print(json.dumps(record, indent=2))
        return 0

    if any(path.is_dir() for path in outputs):
        raise ValueError('An output target is a directory.')
    existing = [path for path in outputs if path.exists() or path.is_symlink()]
    if existing and not args.force:
        names = ', '.join(str(path) for path in existing)
        raise FileExistsError(f'Output already exists: {names} (use --force to overwrite)')

    key = os.environ.get('MIDCODE_API_KEY', '').strip()
    if not key:
        raise ValueError('Set MIDCODE_API_KEY in the environment before making a request.')
    if not re.fullmatch(r'[!-~]+', key):
        raise ValueError('MIDCODE_API_KEY must be a single ASCII token.')

    headers = {'Content-Type': content_type, 'Accept': 'application/json', 'User-Agent': USER_AGENT}
    if args.auth == 'bearer':
        headers['Authorization'] = f'Bearer {key}'
    else:
        headers['X-API-Key'] = key
    request = urllib.request.Request(BASE_URL + endpoint, data=body, headers=headers, method='POST')
    opener = urllib.request.build_opener(NoRedirect())

    for path in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
    job = uuid.uuid4().hex
    record_path = outputs[0].parent / f'request-{job}.json'
    record.update(status='submitting', images=[])
    write_record(record_path, record)
    print(f'Request record: {record_path.resolve()}', flush=True)

    try:
        with opener.open(request, timeout=args.timeout) as response:
            record['status'] = 'response_received'
            record['request_id'] = request_id(response.headers, key)
            write_record(record_path, record)
            result = json.load(response)
        items = result.get('data') if isinstance(result, dict) else None
        if not isinstance(items, list) or not items:
            raise ValueError('Expected a nonempty data array in the API response.')
        gif_output = args.output_format == 'gif'
        record['returned_items'] = len(items)
        if not gif_output and len(items) != args.n:
            raise ValueError(f'Requested {args.n} image(s) and received {len(items)}.')
        for index, item in enumerate(items, start=1):
            try:
                content = image_data(opener, item, args.timeout)
                actual_format, _ = image_format(content)
            except (OSError, http.client.HTTPException, ValueError) as exc:
                if not gif_output:
                    raise
                reason = type(exc).__name__
                if isinstance(exc, urllib.error.HTTPError):
                    reason = f'HTTP {exc.code}'
                    exc.close()
                record.setdefault('unreadable_items', []).append({'index': index, 'error': reason})
                continue
            if actual_format != args.output_format:
                if gif_output:
                    continue
                raise ValueError(f'Requested {args.output_format} and received {actual_format}.')
            output = outputs[len(record['images'])]
            save_image(output, content, args.force)
            record['images'].append(output.name)
            write_record(record_path, record)
            print(output.resolve(), flush=True)
            if len(record['images']) == args.n:
                break
        if len(record['images']) < args.n:
            found = len(record['images'])
            raise ValueError(f'Requested {args.n} GIF(s) and found {found} among {len(items)} returned result(s).')
    except urllib.error.HTTPError as exc:
        if record['status'] == 'submitting':
            record['request_id'] = request_id(exc.headers, key)
        error = f'HTTP {exc.code}'
        exc.close()
    except (json.JSONDecodeError, UnicodeError):
        error = 'The API response is not valid JSON.'
    except (OSError, http.client.HTTPException) as exc:
        error = type(exc).__name__
    except ValueError as exc:
        error = str(exc)
    else:
        record['status'] = 'saved'
        write_record(record_path, record)
        return 0

    record.update(failed_at=record['status'], status='failed_or_unknown', error=error.replace(key, '[REDACTED]'))
    write_record(record_path, record)
    print(f"{record['error']}. Check the request record before resubmitting.", file=sys.stderr)
    return 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
