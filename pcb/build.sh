#!/bin/sh
# Rebuild everything from design.py and board.py: library, schematic, ERC, board, DRC, order files.
# --keep-board leaves the routed board alone. Needs Nix with flakes.
set -e
cd "$(dirname "$0")"
exec nix develop .. --command sh -ec '
  python3 build_lib.py
  python3 gen_schematic.py
  kicad-cli sch erc --severity-all --exit-code-violations -o /tmp/phone-erc.rpt phone.kicad_sch
  [ "$1" = "--keep-board" ] || python3 board.py
  kicad-cli pcb drc --severity-error --schematic-parity --exit-code-violations -o /tmp/phone-drc.rpt phone.kicad_pcb
  python3 export_fab.py
  kicad-cli sch export pdf -o phone-schematic.pdf phone.kicad_sch
  kicad-cli pcb render -o phone.png --side top -w 900 --height 1700 phone.kicad_pcb
' sh "$@"
