#!/bin/sh
set -eu

sudo lpadmin -p label_llama -o PageSize=w72h154.1

mkdir -p /tmp/label-llama
python3 - <<'PY'
from datetime import datetime
from pathlib import Path

timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
Path("/tmp/label-llama/calibration.ps").write_text(
    """%!PS-Adobe-3.0
%%Pages: 1
%%BoundingBox: 0 0 72 154
%%EndComments
%%Page: 1 1
<< /PageSize [72 154] >> setpagedevice
0 154 translate
-90 rotate
0 setgray
0.5 setlinewidth
newpath
10 10 moveto
144 10 lineto
144 62 lineto
10 62 lineto
closepath stroke
/Helvetica-Bold findfont 14 scalefont setfont
14 42 moveto (Label Llama) show
/Helvetica findfont 9 scalefont setfont
14 26 moveto (""" + timestamp + """) show
showpage
%%EOF
""",
    encoding="ascii",
)
PY

lp -d label_llama -n 1 \
  -o PageSize=w72h154.1 \
  -o orientation-requested=3 \
  -o cm-calibration=true \
  /tmp/label-llama/calibration.ps

lpstat -p label_llama
