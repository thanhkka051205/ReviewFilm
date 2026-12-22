#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>

// Stand beside the unpacked distribution. Only copy the files from the build.
// Do not touch an existing install or import settings from the current directory.
static const wchar_t *files[]={
#include "files773.h"
};
static wchar_t folder[32768],dst[32768],msg[32768],cmd[32768];
static const wchar_t name[]=L"Auto Review Studio 7.73";
static int failed(const wchar_t *description,const wchar_t *path){
    swprintf(msg,32768,L"%ls\n%ls",description,path);
    MessageBoxW(NULL,msg,name,MB_ICONERROR);return 1;
}
int WINAPI WinMain(HINSTANCE a,HINSTANCE b,LPSTR line,int state){
    DWORD n=GetModuleFileNameW(NULL,folder,32768);
    if(!n || n>=32768) return 1;
    wchar_t *end=wcsrchr(folder,L'\\');
    if(!end) return 1;
    *end=0;
    if(!SetCurrentDirectoryW(folder))return failed(L"Khong mo duoc thu muc",folder);
    DWORD m=GetEnvironmentVariableW(L"LOCALAPPDATA",folder,32768);
    if(!m || m>32000)return failed(L"Khong tim thay LOCALAPPDATA",L"");
    wcscat(folder,L"\\AutoReviewStudio_773");
    for(size_t i=0;i<sizeof(files)/sizeof(files[0]);i++){
        DWORD attr=GetFileAttributesW(files[i]);
        if(attr==INVALID_FILE_ATTRIBUTES || (attr & (FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)))
            return failed(L"Thieu tep. Hay giai nen day du ban FULL.",files[i]);
    }
    swprintf(msg,32768,L"Cai dat cho tai khoan hien tai vao\n%ls\n\nCan Python 3.12 x64, WebView2 va Internet de tai thu vien va model. Tiep tuc?",folder);
    if(MessageBoxW(NULL,msg,name,MB_YESNO|MB_ICONQUESTION)!=IDYES)return 0;
    if(!CreateDirectoryW(folder,NULL))
        return failed(L"Khong ghi de thu muc da co. Neu da cai, hay mo ReviewStudio.exe hoac chay lai CAI_DAT_773.bat trong thu muc ben duoi.",folder);
    size_t base=wcslen(folder);
    for(size_t i=0;i<sizeof(files)/sizeof(files[0]);i++){
        if(base+wcslen(files[i])+2>=32768)return failed(L"Duong dan qua dai",files[i]);
        swprintf(dst,32768,L"%ls\\%ls",folder,files[i]);
        for(wchar_t *p=dst+base+1;*p;++p) if(*p==L'\\'){
            *p=0;
            if(!CreateDirectoryW(dst,NULL) && GetLastError()!=ERROR_ALREADY_EXISTS)
                return failed(L"Khong tao duoc thu muc",dst);
            *p=L'\\';
        }
        if(!CopyFileW(files[i],dst,TRUE))return failed(L"Khong chep duoc tep",dst);
    }
    m=GetSystemDirectoryW(cmd,32768);
    if(!m || m>32740)return 1;
    wcscat(cmd,L"\\cmd.exe");
    wchar_t args[]=L"cmd.exe /d /c CAI_DAT_773.bat";
    STARTUPINFOW si={0};si.cb=sizeof(si);
    PROCESS_INFORMATION pi={0};
    if(!CreateProcessW(cmd,args,NULL,NULL,FALSE,CREATE_NEW_CONSOLE,NULL,folder,&si,&pi))
        return failed(L"Hay chay CAI_DAT_773.bat trong thu muc",folder);
    CloseHandle(pi.hThread);CloseHandle(pi.hProcess);return 0;
}
