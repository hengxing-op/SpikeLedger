#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <strsafe.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, LPWSTR args, int show) {
    WCHAR dir[MAX_PATH], engine[MAX_PATH], entry[MAX_PATH];
    WCHAR cmd[96] = L"pythonw.exe -I -B -X utf8 start.py";
    BOOL check = (lstrcmpW(args, L"--self-test") == 0);
    if (check) StringCchCatW(cmd, 96, L" --self-test");
    STARTUPINFOW si = {sizeof(si)};
    PROCESS_INFORMATION pi = {0};
    DWORD size = GetModuleFileNameW(NULL, dir, MAX_PATH);
    if (!size || size == MAX_PATH) goto invalid;
    WCHAR *tail = wcsrchr(dir, L'\\');
    if (!tail) goto invalid;
    *tail = L'\0';
    if (FAILED(StringCchCatW(dir, MAX_PATH, L"\\runtime")) ||
        FAILED(StringCchPrintfW(engine, MAX_PATH, L"%s\\pythonw.exe", dir)) ||
        FAILED(StringCchPrintfW(entry, MAX_PATH, L"%s\\start.py", dir)) ||
        GetFileAttributesW(entry) == INVALID_FILE_ATTRIBUTES) goto invalid;
    if (!CreateProcessW(engine, cmd, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi)) goto invalid;
    CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD status = 1;
    GetExitCodeProcess(pi.hProcess, &status);
    CloseHandle(pi.hProcess);
    if (status && status != 2 && !check) goto invalid;
    return (int)status;
invalid:
    if (check) return 1;
    MessageBoxW(NULL, L"Extract the entire ZIP to a short local path and keep the runtime folder next to SpikeLedger.exe.\n\n"
        L"Please use a 64-bit Windows PC.", L"SpikeLedger", MB_ICONERROR | MB_OK);
    return 1;
}
