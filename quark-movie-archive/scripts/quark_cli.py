#!/usr/bin/env python3
"""Run the installed official Quark CLI with bounded, credential-free output."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

COMMANDS = ('version', 'resolve-agent', 'get-user-info', 'share-detail',
            'share-search', 'search', 'browse', 'create-folder', 'saveas')
READ_OPTIONS = {
    'share-detail': {'--url', '--pdir-fid', '--page', '--size'},
    'share-search': {'--url', '--keyword', '--page', '--size'},
    'search': {'--keyword', '--search-type', '--parent-fid', '--size', '--stdout-only'},
    'browse': {'--parent-fid', '--all', '--size', '--page'},
}
FILE_FIELDS = ('fid', 'parent_fid', 'filename', 'size', 'file_type', 'category',
               'obj_category', 'created_at', 'updated_at', 'includeItems',
               'full_path', 'path', 'duration')


def pick(data, keys):
    return {k: data[k] for k in keys if k in data}


def scrub(text):
    text = re.sub(r'(?i)\b(?:cookie|set-cookie|authorization)\s*[:=][^\r\n]*',
                  '[hidden]', str(text))
    return re.sub(r'''(?ix)(bearer\s+|(?:\b(?:\w*token|access[-_]token|refresh[-_]token|pwd|
                  passcode|password|auth_code)\b["']?\s*[:=]\s*["']?))[^\s,;&"']+''',
                  r'\1[hidden]', text)


def safe_record(record, command):
    out = pick(record, ('code', 'action', 'type'))
    if 'msg' in record and not (command == 'get-user-info' and record.get('code') == 0):
        out['msg'] = scrub(record['msg'])
    data = record.get('data') or {}
    data = data if isinstance(data, dict) else {}
    if record.get('type') == 'artifact' and command in ('search', 'browse'):
        out['data'] = pick(data, ('file_path', 'count', 'format', 'description'))
    elif command == 'get-user-info':
        account = data.get('userInfo') or {}
        nickname = str(account.get('nickname') or '')
        nickname = re.sub(r'\d{7,}', lambda m: '***' + m.group()[-4:], nickname)
        out['data'] = {'nickname': nickname, 'vip_type': (data.get('vipInfo') or {}).get('vipType')}
        for field in ('mobile', 'phone', 'phoneNumber', 'mobilePhone'):
            phone = str(account.get(field) or '')
            if re.fullmatch(r'[+\d* -]{3,}\d{4}', phone):
                out['data']['phone_suffix'] = phone[-4:]
                break
    else:
        out['data'] = pick(data, ('file_count', 'total', 'current_page', 'has_next_page',
            'hasMore', 'file_path', 'count', 'parent_fid',
            'fid', 'full_path', 'save_path', 'task_id', 'task_type', 'status'))
        if command == 'share-detail':
            out['data']['share_title'] = (data.get('token_info') or {}).get('title')
            out['data']['share_info'] = pick(data.get('share_info') or {}, ('file_num',))
        for key in ('files', 'file_list'):
            if isinstance(data.get(key), list):
                out['data'][key] = [pick(f, FILE_FIELDS) for f in data[key] if isinstance(f, dict)]
        if isinstance(data.get('save_as'), dict):
            out['data']['save_as'] = pick(data['save_as'], ('to_pdir_fid', 'to_pdir_name'))
    if isinstance(record.get('notice'), dict) and record['notice'].get('text'):
        out['notice'] = pick(record['notice'], ('kind', 'text'))
    return out


def check_scope(options, parser):
    args = options.arguments
    if any(a.split('=', 1)[0] in ('--verbose', '--session-input', '--session-id',
                                  '--allow-write') for a in args):
        parser.error('Use wrapper options. Verbose mode is disabled.')
    if options.command not in ('saveas', 'create-folder'):
        if options.allow_write:
            parser.error('Do not use --allow-write with read-only commands')
        allowed = READ_OPTIONS.get(options.command, set())
        it = iter(args)
        seen = set()
        for arg in it:
            if arg not in allowed or arg in seen:
                parser.error('Unexpected or repeated read option')
            seen.add(arg)
            if arg not in ('--all', '--stdout-only'):
                value = next(it, '')
                if not value.strip() or value.startswith('-'):
                    parser.error('Expected a value for the read option')
        if options.command in ('share-detail', 'share-search'):
            if '--url' not in seen:
                parser.error('A share URL is required')
            url = args[args.index('--url') + 1]
            if not re.fullmatch(r'https://pan\.quark\.cn/s/[A-Za-z0-9_-]+/?(?:\?[^\s#]+)?(?:#[^\s]*)?', url):
                parser.error('Expected an official Quark share URL')
        if options.command in ('search', 'share-search') and '--keyword' not in seen:
            parser.error('A search term is required')
        if options.command == 'browse' and '--parent-fid' not in seen:
            parser.error('Specify the directory to inspect')
        return
    if not options.allow_write:
        parser.error('Read-only by default. Explicit authorization is required for writes.')
    required = {'--url', '--fid-list'} if options.command == 'saveas' else {'--dir-path', '--parent-fid'}
    allowed = required | ({'--to-pdir-fid'} if options.command == 'saveas' else set())
    keys = args[::2]
    if (len(args) % 2 or len(keys) != len(set(keys)) or not required <= set(keys) <= allowed or
            any(not v.strip() or v.startswith('-') for v in args[1::2])):
        parser.error('Specify one explicit selection and only supported destination options')
    params = dict(zip(keys, args[1::2]))
    if options.command == 'create-folder':
        name = params['--dir-path']
        if name in ('.', '..') or '/' in name or '\\' in name:
            parser.error('Specify one child folder name')
    else:
        if not re.fullmatch(r'https://pan\.quark\.cn/s/[A-Za-z0-9_-]+/?(?:\?[^\s#]+)?(?:#[^\s]*)?', params['--url']):
            parser.error('Expected an official Quark share URL')
        fids = params['--fid-list'].split(',')
        if len(set(fids)) != len(fids) or any(f in ('', '0') or re.search(r'\s', f) for f in fids):
            parser.error('Expected distinct, explicit file identifiers')


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session-input', required=True)
    parser.add_argument('--session-id', required=True)
    parser.add_argument('--allow-write', action='store_true', help='only for explicitly authorized mutations')
    parser.add_argument('command', choices=COMMANDS)
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    options = parser.parse_args(argv)
    if not re.fullmatch(r'\d+-[A-Za-z0-9]{6}', options.session_id):
        parser.error('session-id must be UnixSeconds-sixRandomCharacters')
    check_scope(options, parser)
    codex_root = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    skill_root = codex_root / 'skills' / 'quarkclouddrive'
    cli = skill_root / 'scripts' / 'quark-drive.cjs'
    if not cli.is_file():
        parser.error('Existing official quarkclouddrive CLI not found')
    bundled = Path('/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node')
    node = str(bundled) if bundled.is_file() else shutil.which('node')
    if not node:
        parser.error('Node not found in PATH or ChatGPT bundle')
    env = dict(os.environ)
    common = ['--session-input', options.session_input, '--session-id', options.session_id]
    try:
        env.setdefault('QK_AGENT_ID', 'codex')
        verb = '--version' if options.command == 'version' else options.command
        command = [node, str(cli), verb] + options.arguments
        if options.command != 'version':
            command += common
        completed = subprocess.run(command, capture_output=True, text=True, env=env,
                                   timeout=960 if options.command == 'saveas' else 120)
    except subprocess.TimeoutExpired:
        print(json.dumps({'type': 'result', 'code': -1, 'msg': 'CLI timed out',
                          'outcome': 'unknown', 'retry_automatically': False}))
        return 2
    if options.command in ('version', 'resolve-agent'):
        value = completed.stdout.strip()
        pattern = r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?' if options.command == 'version' else r'QK_AGENT_ID=[A-Za-z0-9_-]+'
        if completed.returncode == 0 and re.fullmatch(pattern, value):
            print(value)
            return 0
    else:
        found = False
        ok = False
        for line in completed.stdout.splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict) and record.get('type') in ('result', 'artifact', 'progress', 'list'):
                print(json.dumps(safe_record(record, options.command), ensure_ascii=False), flush=True)
                if record.get('type') == 'result':
                    found = True
                    ok = record.get('code') == 0 and record.get('action') == options.command
                    if options.command == 'saveas':
                        ok = ok and (record.get('data') or {}).get('status') == 2
        if found:
            return completed.returncode or (0 if ok else 2)
    print(json.dumps({'type': 'result', 'code': -1, 'msg': 'No recognizable result; raw output withheld',
                      'outcome': 'unknown', 'retry_automatically': False}))
    return completed.returncode or 2


if __name__ == '__main__':
    sys.exit(run())
