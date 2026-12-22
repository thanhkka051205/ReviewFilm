#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>
int WINAPI WinMain(HINSTANCE a,HINSTANCE b,LPSTR line,int state){
    wchar_t folder[32768], cmd[32768];
    DWORD n=GetModuleFileNameW(NULL,folder,32768);
    if(!n || n>=32768) return 1;
    wchar_t *end=wcsrchr(folder,L'\\');
    if(!end) return 1;
    *end=0;
    DWORD m=GetSystemDirectoryW(cmd,32768);
    if(!m || m>32740) return 1;
    wcscat(cmd,L"\\cmd.exe");
    wchar_t args[]=L"cmd.exe /d /c CHAY_STUDIO.bat";
    STARTUPINFOW si={0};si.cb=sizeof(si);
    PROCESS_INFORMATION pi={0};
    if(!SetCurrentDirectoryW(folder) || GetFileAttributesW(L"CHAY_STUDIO.bat")==INVALID_FILE_ATTRIBUTES ||
       !CreateProcessW(cmd,args,NULL,NULL,FALSE,CREATE_NEW_CONSOLE,NULL,folder,&si,&pi)){
        MessageBoxW(NULL,L"Khong the mo CHAY_STUDIO.bat. Hay giai nen day du thu muc.",L"Auto Review Studio 7.73",MB_ICONERROR);
        return 1;
    }
    CloseHandle(pi.hThread);CloseHandle(pi.hProcess);return 0;
}
