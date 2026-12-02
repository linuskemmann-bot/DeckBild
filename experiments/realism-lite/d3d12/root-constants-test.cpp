#include "runway-root-constants.h"
#include <iostream>
#include <stdexcept>
using realism::runway::RootConstants;
void req(bool v){if(!v)throw std::runtime_error("root constant assertion");}
int main(){try{
 RootConstants s;unsigned counts[]={4,0,3};req(s.Begin(1,counts,3));
 uint32_t first[]={10,20},tail[]={30,40},second[]={1,2,3},change=99;
 req(s.Write(1,0,0,2,first));req(!s.Ready(1));
 req(s.Write(1,0,2,2,tail));req(s.Write(1,2,0,3,second));
 req(s.Write(1,0,1,1,&change));req(s.Ready(1));unsigned n=0;
 req(s.Replay(1,[&](unsigned i,unsigned count,const uint32_t* words){
   ++n;if(i==0){req(count==4&&words[0]==10&&words[1]==99&&words[2]==30&&words[3]==40);}
   else{req(i==2&&count==3&&words[0]==1&&words[1]==2&&words[2]==3);}
 }));req(n==2);
 req(!s.Replay(2,[&](auto...){req(false);}));
 req(!s.Write(1,0,4,1,&change)&&!s.Ready(1));
 req(s.Begin(2,counts,3));req(!s.Ready(2));
 req(!s.Write(1,0,0,2,first)&&!s.Ready(2));
 unsigned wide[]={64};uint32_t all[64]{};req(s.Begin(3,wide,1));req(s.Write(3,0,0,64,all));req(s.Ready(3));
 s.Invalidate();req(!s.Ready(3));
 unsigned overflow[]={64,1};req(!s.Begin(4,overflow,2));
 std::cout<<"PASS: partial and overlapping root constant updates preserve all initialized words; unknown, stale and invalid ranges denied\n";
 return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
