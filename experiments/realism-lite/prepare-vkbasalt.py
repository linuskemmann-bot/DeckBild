#!/usr/bin/env python3
"""Generate an isolated vkBasalt test profile, never edit Steam launch options."""
import argparse
import re
import shlex
from pathlib import Path

PRESETS = {'lite': '0.35', 'balanced': '0.65', 'strong': '1.00'}
TOKEN = '> = 0.35;'


def prepare(source, root, appid, preset, sdr):
    if not sdr:
        raise ValueError('Disable HDR in SteamOS and the game, then pass --sdr.')
    if not re.fullmatch(r'[1-9][0-9]{0,9}', appid) or preset not in PRESETS:
        raise ValueError('Invalid app ID or preset.')
    folder = Path(root).expanduser().resolve() / appid / preset
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+', str(folder)):
        raise ValueError('Use an absolute profile path without spaces or special characters.')
    shader = Path(source).read_text(encoding='utf-8')
    if shader.count(TOKEN) != 1:
        raise ValueError('Unexpected shader template; refusing to modify it.')
    shader = shader.replace(TOKEN, '> = ' + PRESETS[preset] + ';')
    fx = folder / 'DeckBildRealismLite.fx'
    conf = folder / 'vkBasalt.conf'
    log = folder / 'vkBasalt.log'
    config = ('effects = realism\nrealism = ' + str(fx) +
              '\nreshadeIncludePath = ' + str(folder) +
              '\nreshadeTexturePath = ' + str(folder) +
              '\ndepthCapture = off\nenableOnLaunch = True\ntoggleKey = Home\n')
    # Reject redirected app/profile directories, and never replace an existing file.
    if folder.parent.is_symlink() or folder.is_symlink():
        raise ValueError('Symlinked profile directory refused.')
    folder.mkdir(parents=True, exist_ok=True)
    expected = {fx: shader, conf: config}
    for path, content in expected.items():
        if path.is_symlink() or (path.exists() and (not path.is_file() or path.read_text(encoding='utf-8') != content)):
            raise ValueError('Existing profile differs; no files replaced: ' + str(path))
    if log.is_symlink() or (log.exists() and not log.is_file()):
        raise ValueError('Unsafe log path.')
    for path, content in expected.items():
        if not path.exists():
            with path.open('x', encoding='utf-8') as stream:
                stream.write(content)
    prefix = ' '.join(('ENABLE_VKBASALT=1', 'VKBASALT_CONFIG_FILE=' + shlex.quote(str(conf)),
                       'VKBASALT_LOG_LEVEL=debug', 'VKBASALT_LOG_FILE=' + shlex.quote(str(log))))
    return prefix + ' %command%'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('appid')
    p.add_argument('--preset', choices=PRESETS, default='lite')
    p.add_argument('--model', choices=('classic', 'local-light', 'neural'), default='classic')
    p.add_argument('--sdr', action='store_true')
    p.add_argument('--root', type=Path, default=Path.home()/'.local/share/deckbild-realism-test')
    args = p.parse_args()
    try:
        name = {'classic': 'DeckBildRealismLite.fx', 'local-light': 'DeckBildLocalLight.fx', 'neural': 'DeckBildNeuralRealism.fx'}[args.model]
        root = args.root / args.model if args.model != 'classic' else args.root
        print(prepare(Path(__file__).with_name(name), root, args.appid, args.preset, args.sdr))
    except (OSError, ValueError) as err:
        p.exit(2, str(err) + '\n')


if __name__ == '__main__':
    main()
