import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import argparse
from core.game import Game


def main():
    ap = argparse.ArgumentParser(description="Star Freighter")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--load", default=None, help="path to a save file")
    ap.add_argument("--ui", choices=["qt", "kivy"], default="qt")
    args = ap.parse_args()

    if args.load:
        from core.save import load
        game = load(args.load)
    else:
        game = Game(seed=args.seed)

    if args.ui == "qt":
        try:
            from ui_qt.app import run
        except ImportError as exc:
            print(f"PySide6 unavailable ({exc}); falling back to Kivy.")
            from ui_kivy.app import GameApp
            GameApp(game=game).run()
            return
        raise SystemExit(run(game))

    from ui_kivy.app import GameApp
    GameApp(game=game).run()


if __name__ == "__main__":
    main()
