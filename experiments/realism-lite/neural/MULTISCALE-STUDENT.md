# Two-resolution student (development only)
Existing independently rendered material pairs, pinned research archive 15494866960.
Compare local12 (375 parameters), local15 (468), multiscale local12/coarse8
(623: 27*12+12+27*8+8+20*3+3). Nominal matrix work 360, 450, 438 MAC/low pixel
respectively (excludes feature interpolation, pooling, activation, output
composition, memory). Coarse branch runs on half-width/height of the existing
low-resolution grid, bilinearly interpolates hidden features before the
shared RGB residual head. Joint training from own render pairs, no NVIDIA weights.
Two seeds per variant; validation picks seed, development scene only for reporting.
All four scenes have been used or inspected historically, so the results do not
establish independent generalization. Keep current runtime defaults.
