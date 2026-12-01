"""Real SDK UI compositor: opaque UI byte exact, transparent scene changed,
and original render/FG input unchanged. No claim about composited game HUDs."""
from pathlib import Path
import sys,numpy as np
p=Path(sys.argv[1])
def read(name):return np.fromfile(p/name,dtype='u1').reshape(96,128,4)
for mode in range(4):
    a=read(f'ffx-ui-{mode}-0.rgba8');b=read(f'ffx-ui-{mode}-1.rgba8')
    x=read(f'ffx-scene-{mode}-0.rgba8');y=read(f'ffx-scene-{mode}-1.rgba8')
    np.testing.assert_array_equal(x,y)
    np.testing.assert_array_equal(a[:,:32],b[:,:32])
    np.testing.assert_array_equal(a[:,:32,:3],np.broadcast_to([210,90,35],(96,32,3)))
    np.testing.assert_array_equal(a[:,:,3],b[:,:,3])
    np.testing.assert_array_equal(a[:,64:,:3],x[:,64:,:3])
    assert np.any(a[:,64:,:3]!=b[:,64:,:3])
    assert np.max(np.abs(b[:,32:64,:3].astype('i2')-a[:,32:64,:3].astype('i2')))<=12
    print(f'ffx_ui_case={mode} opaque_hud_exact=1 original_scene_exact=1 transparent_scene_changed=1')
print('ffx_original_sdk_ui_protection_verified=4')

for k in range(2):
    base=read(f'provider-base-{k}.rgba8')
    a=read(f'provider-pair-0-{k}.rgba8');b=read(f'provider-pair-1-{k}.rgba8')
    np.testing.assert_array_equal(a,b)
    np.testing.assert_array_equal(a[:,:32],base[:,:32])
    np.testing.assert_array_equal(a[:,:,3],base[:,:,3])
    assert np.any(a[:,64:,:3]!=base[:,64:,:3])
np.testing.assert_array_equal(read('provider-unverified.rgba8'),read('provider-base-0.rgba8'))
np.testing.assert_array_equal(read('provider-bad-plan.rgba8'),read('provider-base-0.rgba8'))
np.testing.assert_array_equal(read('provider-closed.rgba8'),read('provider-base-1.rgba8'))
print('ffx_provider_session_actual_compositor_and_bypass_verified=2_pairs')
