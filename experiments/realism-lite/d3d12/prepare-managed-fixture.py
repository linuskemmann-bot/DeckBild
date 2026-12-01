from pathlib import Path
src=Path('../optiscaler-input/RealismHost.h').read_text()
assert src.count('// One explicitly authorized SDR diagnostic per process.')==1
src=src.split('// One explicitly authorized SDR diagnostic per process.')[0]+'\n}\n'
src=src.replace('#include <NVNGX_Parameter.h>','').replace('realism-kernel/','').replace('#include "RealismInput.h"','#include "../optiscaler-input/RealismInput.h"')
Path('managed-preview-extracted.h').write_text(src)
