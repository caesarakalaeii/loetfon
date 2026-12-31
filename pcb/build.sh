#!/bin/sh
# Rebuild everything from design.py and board.py: library, schematic, ERC, board, DRC, order files.
# Usage: build.sh [mx] [--keep-board]. Without mx: the kit board in pcb/. With mx: the team's prototype
# with sockets for MX keyboard switches, in pcb/mx/. --keep-board leaves the routed board alone.
# Needs Nix with flakes.
set -e
cd "$(dirname "$0")"
export VARIANT=kit P=phone
if [ "$1" = mx ]; then
  shift
  export VARIANT=mx P=mx/phone-mx
  sed 's/"phone\.kicad/"phone-mx.kicad/; s/"name": "phone"/"name": "phone-mx"/' phone.kicad_pro > "$P.kicad_pro"
fi
exec nix develop .. --command sh -ec '
  python3 build_lib.py
  python3 gen_schematic.py
  kicad-cli sch erc --severity-all --exit-code-violations -o /tmp/phone-erc.rpt $P.kicad_sch
  [ "$1" = "--keep-board" ] || python3 board.py
  kicad-cli pcb drc --severity-error --schematic-parity --exit-code-violations -o /tmp/phone-drc.rpt $P.kicad_pcb
  python3 export_fab.py
  kicad-cli sch export pdf -o $P-schematic.pdf $P.kicad_sch
  kicad-cli pcb render -o $P.png --side top -w 900 --height 1700 $P.kicad_pcb
' sh "$@"
