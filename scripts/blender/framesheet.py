"""Tile tools/frames.mjs output (t*.jpg) into sheet.png, 4 per row.
usage: Blender -b --python tools/framesheet.py -- <dir>"""
import sys, os, glob
sys.path.insert(0, os.path.expanduser('~/.claude/skills/portfolio-prompt-builder/scripts/blender'))
from common import contact_sheet
d = os.path.abspath(sys.argv[sys.argv.index('--') + 1])
contact_sheet(sorted(glob.glob(d + '/t*.jpg')), 4, d + '/sheet.png', tile=(480, 300))
