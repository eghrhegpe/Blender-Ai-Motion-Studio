from pathlib import Path
import json,base64,hashlib
p=Path('originals/original-quality/view-14.jpg'); b=p.read_bytes()
receipt=json.load(open('originals/original-quality/receipt.json'))
f=next(f for f in receipt['frames'] if f['file']=='view-14.jpg')
assert f['sha256']==hashlib.sha256(b).hexdigest()
h=Path('motion_lab.section.html').read_text().replace('__HERO__','data:image/jpeg;base64,'+base64.b64encode(b).decode()).replace('__BUNDLE__',Path('motion_lab.bundle.js').read_text().replace('</script','<\\/script'))
Path('motion-section-ready.html').write_text(h)
