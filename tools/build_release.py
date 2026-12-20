import argparse
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def checked_version(root, tag=None):
    """Return the archive version without the Git tag's leading v."""
    if tag:
        version = tag[1:] if tag.startswith('v') else tag
    else:
        meta = json.loads((root / 'compat.json').read_text(encoding='utf-8'))
        version = meta['translation_version']
    # The version becomes part of a directory name on Windows and Linux.
    if not isinstance(version, str) or not version.strip() or any(c in version for c in '/\\:\0'):
        raise ValueError('版本号不能为空或包含路径分隔符')
    return version


def build(root, version):
    lang = root / 'language' / 'zh_CN'
    if not lang.is_dir():
        raise SystemExit('missing language/zh_CN')
    staging = root / 'dist' / ('RyonaRPG-zh_CN-' + version)
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    shutil.copytree(lang, staging / 'language' / 'zh_CN')
    for name in ('启动中文版.bat', '安装说明.txt'):
        shutil.copy2(root / 'launcher' / name, staging / name)
    for name in ('compat.json', 'README.md', 'NOTICE.md', 'CHANGELOG.md'):
        if (root / name).is_file():
            shutil.copy2(root / name, staging / name)
    compat_out = staging / 'compat.json'
    if compat_out.is_file():
        meta = json.loads(compat_out.read_text(encoding='utf-8'))
        if meta.get('translation_version') != version:
            meta['translation_version'] = version
            compat_out.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + '\n',
                                  encoding='utf-8', newline='\n')
    zip_path = staging.parent / (staging.name + '.zip')
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(staging.rglob('*')):
            if p.is_file():
                z.write(p, p.relative_to(staging.parent))
    print('built', zip_path)


def main():
    parser = argparse.ArgumentParser(description='检查汉化版本并构建本地发布包')
    github_tag = os.environ.get('GITHUB_REF_NAME', '') if os.environ.get('GITHUB_REF_TYPE') == 'tag' else None
    parser.add_argument('--tag', default=github_tag, help='核对预期的 Git 标签，不创建标签')
    parser.add_argument('--check-only', action='store_true', help='只检查版本，不打包')
    args = parser.parse_args()
    try:
        version = checked_version(ROOT, args.tag)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f'版本检查失败，{exc}')
    print(f'版本检查通过 v{version}')
    if not args.check_only:
        build(ROOT, version)


if __name__ == '__main__':
    main()
