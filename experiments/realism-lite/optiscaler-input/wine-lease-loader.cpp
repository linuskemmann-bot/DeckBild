// Load a native PE DLL via Wine's real LoadLibrary, then accept bounded commands.
#include <windows.h>
#include <cstdio>
#include <cstring>
int main(){
 HMODULE m=LoadLibraryW(L".\\dxgi.dll");
 if(!m){std::printf("LOAD_FAILED %lu\n",GetLastError());return 2;}
 using Fn=BOOL(WINAPI*)(char*,UINT);
 auto f=reinterpret_cast<Fn>(GetProcAddress(m,"ProbeLease"));
 if(!f)return 3;
 std::puts("READY");std::fflush(stdout);
 char cmd[64]{};
 while(std::fgets(cmd,sizeof(cmd),stdin)){
  if(!std::strcmp(cmd,"quit\n"))break;
  if(std::strcmp(cmd,"probe\n"))return 4;
  char run[33]{};
  const bool ok=f(run,sizeof(run));
  std::printf("PERMIT %s\n",ok?run:"none");std::fflush(stdout);
 }
 FreeLibrary(m);return 0;
}
