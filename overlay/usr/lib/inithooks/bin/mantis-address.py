#!/usr/bin/python3
"""Configure the canonical HTTPS address used by Mantis."""
import argparse
import ipaddress
import os
import re
import sys
from urllib.parse import quote, unquote, urlsplit

from libinithooks import inithooks_cache
from libinithooks.dialog_wrapper import Dialog

CONF = '/var/www/mantis/config/config_inc.php'
ERROR = 'Enter the HTTPS address people use to open Mantis, including any path.'


def site_address(value):
    try:
        value = value.strip()
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            return None
        parsed = urlsplit(value if '://' in value else '//' + value)
        host, port = parsed.hostname, parsed.port
    except ValueError:
        return None
    if (not host or parsed.scheme not in ('', 'https') or parsed.username or
            parsed.password or parsed.query or
            parsed.fragment or port == 0):
        return None
    path = parsed.path.rstrip('/')
    decoded = unquote(path)
    if (re.search(r'%(?![0-9a-fA-F]{2})', path) or '\\' in decoded or
            any(ord(char) < 32 or ord(char) == 127 for char in decoded) or
            any(part in ('.', '..') for part in decoded.split('/'))):
        return None
    host = host.lower().rstrip('.')
    if host in ('localhost', 'default', 'example.com', 'www.example.com'):
        return None
    try:
        address = ipaddress.ip_address(host)
        host = f'[{address}]' if address.version == 6 else str(address)
    except ValueError:
        if len(host) > 253 or not all(re.fullmatch(
                r'(?!-)[a-z0-9-]{1,63}(?<!-)', label) for label in host.split('.')):
            return None
    return host + (f':{port}' if port and port != 443 else '') + quote(
        path, safe='/%-._~!$&()*+,;=:@')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--domain', default='')
    value = parser.parse_args().domain
    if value.upper() == 'DEFAULT' and os.environ.get('_TURNKEY_INIT') and sys.stdin.isatty():
        value = ''
    if not value:
        dialog = Dialog('TurnKey Linux - First boot configuration')
        with open(CONF, encoding='utf-8') as source:
            configured = re.search(r"^\s*\$g_path\s*=\s*['\"]([^'\"]+)['\"]\s*;",
                                   source.read(), re.MULTILINE)
        current = site_address(configured.group(1) if configured else '') or ''
        while True:
            value = dialog.get_input('Mantis address',
                'Enter the HTTPS address people use to open Mantis, including '
                'any path. Change this later in Advanced Menu > Reconfigure.', current)
            domain = site_address(value)
            if domain:
                break
            dialog.error(ERROR)
    else:
        domain = site_address(value)
        if not domain:
            print(ERROR, file=sys.stderr)
            return 1
    with open(CONF, encoding='utf-8') as source:
        contents = source.read()
    contents = re.sub(r'^\s*\$g_path\s*=.*?;\s*$', '', contents, flags=re.MULTILINE)
    setting = "$g_path = 'https://" + domain + "/';\n"
    if '?>' in contents:
        contents = contents.replace('?>', setting + '?>', 1)
    else:
        contents = contents.rstrip() + '\n' + setting
    with open(CONF, 'w', encoding='utf-8') as target:
        target.write(contents)
    inithooks_cache.write('APP_DOMAIN', domain)
    return 0


if __name__ == '__main__':
    sys.exit(main())
