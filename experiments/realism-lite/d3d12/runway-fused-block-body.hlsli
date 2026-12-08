// Review-only fused depthwise and pointwise residual block. All 128 lanes
// participate in the barrier, including the final partial workgroup.
// One pixel occupies 16 lanes. A block reads only src and writes only dst.
if(mode==5){
    if(N!=16||F!=2||reserved!=2||Ch!=11)return; // uniform dispatch constants
    bool valid=i<lp*16;
    uint c=i%16,pixel=i/16;
    float depth=0,prior=0;
    if(valid){
       prior=a[src+i];
       uint px=pixel%lw,py=pixel/lw;
       depth=k[woff+16*9+c];
       int dilation=int(max(1u,aux));
       for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
          int xx=int(px)+dx*dilation,yy=int(py)+dy*dilation;
          if(xx>=0&&yy>=0&&xx<int(lw)&&yy<int(lh))
             depth+=a[src+(uint(yy)*lw+uint(xx))*16+c]*k[woff+c*9+uint((dy+1)*3+dx+1)];
       }
    }
    blockDepth[lane]=max(depth,0.);
    GroupMemoryBarrierWithGroupSync();
    if(valid){
       uint mix=woff+16*9+16;
       float v=k[mix+16*16+c];
       uint base=lane-c;
       for(uint j=0;j<16;j++)v+=blockDepth[base+j]*k[mix+c*16+j];
       a[dst+i]=prior+v;
    }
    return;
}
