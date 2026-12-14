"""Tile capture_frames.mjs output (t*.jpg) into sheet.png, 4 per row, in time order.
usage: Blender -b --python scripts/blender/framesheet.py -- <dir>"""
import sys, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import contact_sheet
d = os.path.abspath(sys.argv[sys.argv.index('--') + 1])
contact_sheet(sorted(glob.glob(d + '/t*.jpg')), 4, d + '/sheet.png', tile=(480, 300))
