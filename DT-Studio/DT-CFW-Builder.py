import sys
from pathlib import Path

if __name__ == "__main__":
    if sys.argv[1:2] == ["--verify-mixed"]:
        if len(sys.argv)!=4:
            sys.exit(2)
        try:
            import mixed_bank as mix
            mix.verify_offline(mix.base_from(Path(sys.argv[2])),Path(sys.argv[3]))
        except Exception as error:
            if sys.stderr is not None:
                print(error,file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    from dt_app import run
    run("builder")
