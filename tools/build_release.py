import argparse
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def checked_version(root, tag=None):
    """Return the archive version without the Git tag's leading v."""
    meta = json.loads((root / 'compat.json').read_text(encoding='utf-8'))
    game = meta['game_version']
    version = meta['translation_version']
    if not isinstance(game, str) or not re.fullmatch(r'(Core|Dev)[0-9]{4}', game):
        raise ValueError(f'game_version 应为 Core 或 Dev 加四位数字，实际为 {game!r}')
    if not isinstance(version, str) or not re.fullmatch(game + r'\.(0|[1-9][0-9]*)', version):
        raise ValueError(f'translation_version 应为 {game}.<修订号>，实际为 {version!r}')
    release = meta['reference_releases']['classic_japanese']['release']
    if release != game:
        raise ValueError(f'classic_japanese.release 应为 {game}，实际为 {release!r}')

    expected = 'v' + version
    if tag is not None and tag != expected:
        raise ValueError(f'发布标签应为 {expected}，实际为 {tag!r}')
    changelog = (root / 'CHANGELOG.md').read_text(encoding='utf-8')
    latest = re.search(r'^##[ \t]+(\S+)', changelog, re.MULTILINE)
    if not latest or latest[1] != expected:
        raise ValueError(f'CHANGELOG.md 首个二级标题应以 ## {expected} 开头')
    for filename in ('README.md', 'AGENT.md'):
        text = (root / filename).read_text(encoding='utf-8')
        for label, value in (('适用原版', game), ('当前汉化版本', expected)):
            found = re.findall(rf'^- {label} `([^`]+)`', text, re.MULTILINE)
            if found != [value]:
                raise ValueError(f'{filename} 中的{label}应为 {value}，实际为 {found!r}')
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
        shutil.copy2(root / name, staging / name)
    zip_path = staging.parent / (staging.name + '.zip')
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(staging.rglob('*')):
            if p.is_file():
                z.write(p, p.relative_to(staging.parent))
    print('built', zip_path)


def main():
    parser = argparse.ArgumentParser(description='检查汉化版本并构建本地发布包')
    parser.add_argument('--tag', help='核对预期的 Git 标签，不创建标签')
    parser.add_argument('--check-only', action='store_true', help='只检查版本，不打包')
    args = parser.parse_args()
    try:
        version = checked_version(ROOT, args.tag)
        if os.environ.get('GITHUB_REF_TYPE') == 'tag':
            actual = os.environ.get('GITHUB_REF_NAME', '')
            if actual != 'v' + version:
                raise ValueError(f'GitHub 标签应为 v{version}，实际为 {actual!r}')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f'版本检查失败，{exc}')
    print(f'版本检查通过 v{version}')
    if not args.check_only:
        build(ROOT, version)


if __name__ == '__main__':
    main()
