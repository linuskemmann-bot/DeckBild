// Common shader-model 5.1 port of the same reference CNN weight ABI.
StructuredBuffer<float> x:register(t0);
StructuredBuffer<float> k:register(t1);
RWStructuredBuffer<float> a:register(u0);
RWStructuredBuffer<float> outRgb:register(u1);
cbuffer Settings:register(b0){uint mode,W,H,Ch,N,F,src,aux,dst,woff,enabled,reserved;};
[numthreads(128,1,1)]
void main(uint3 id:SV_DispatchThreadID){
 uint i=id.x;
 uint lw=W/F,lh=H/F,lp=lw*lh,full=W*H;
 if(mode==4){
   if(i>=full*3)return;
   uint pixel=i/3,c=i%3,px=pixel%W,py=pixel/W;
   float orig=x[(reserved!=0?lp:full)*Ch+i];
   if(enabled!=1){outRgb[i]=orig;return;}
   float2 uv=(float2(px,py)+.5)*float2(lw,lh)/float2(W,H)-.5;
   int2 b=int2(floor(uv)),lim=int2(lw,lh)-1;float2 f=frac(uv);
   float v=0;
   for(int y=0;y<2;y++)for(int x0=0;x0<2;x0++){
      int2 q=clamp(b+int2(x0,y),int2(0,0),lim);
      v+=a[src+(uint(q.y)*lw+uint(q.x))*3+c]*(x0==0?1-f.x:f.x)*(y==0?1-f.y:f.y);
   }
   if(aux==1){
      if(reserved!=2||Ch!=11||x[lp*Ch+full*3+pixel]!=1.0){outRgb[i]=orig;return;}
      uint base=lp*Ch+pixel*3;
      float peak=max(x[base],max(x[base+1],x[base+2]));
      float floorRGB=min(x[base],min(x[base+1],x[base+2]));
      float strength=saturate((.98-peak)/.12)*saturate((peak-.005)/.035);
      float cap=.1*(.25+.75*saturate(peak-floorRGB+.1));
      v=clamp(v,-cap,cap)*strength;
   } else if(aux!=0){outRgb[i]=orig;return;}
   outRgb[i]=clamp(orig+v,0.,1.);return;
 }
 uint width=mode==3?3:N;
 if(i>=lp*width)return;
 uint pixel=i/width,c=i%width,px=pixel%lw,py=pixel/lw;
 float v=0;
 if(mode==0){
   v=k[woff+N*Ch+c];
   for(uint j=0;j<Ch;j++){
     float z=0;
     if(reserved!=0)z=x[pixel*Ch+j];
     else{
       for(uint dy=0;dy<F;dy++)for(uint dx=0;dx<F;dx++)
         z+=x[((py*F+dy)*W+px*F+dx)*Ch+j];
       z/=float(F*F);
     }
     v+=z*k[woff+c*Ch+j];
   }
   a[dst+i]=max(v,0.);return;
 }
 if(mode==1){
   v=k[woff+N*9+c];
   for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
     int dilation=int(max(1u,aux));
     int xx=int(px)+dx*dilation,yy=int(py)+dy*dilation;
     if(xx>=0&&yy>=0&&xx<int(lw)&&yy<int(lh))
       v+=a[src+(uint(yy)*lw+uint(xx))*N+c]*k[woff+c*9+uint((dy+1)*3+dx+1)];
   }
   a[dst+i]=max(v,0.);return;
 }
 if(mode==2){
   v=k[woff+N*N+c];
   for(uint j=0;j<N;j++)v+=a[aux+pixel*N+j]*k[woff+c*N+j];
   a[dst+i]=a[src+i]+v;return;
 }
 if(mode==3){
   v=k[woff+3*N+c];
   for(uint j=0;j<N;j++)v+=a[src+pixel*N+j]*k[woff+c*N+j];
   a[dst+i]=.1*tanh(v);return;
 }
}
