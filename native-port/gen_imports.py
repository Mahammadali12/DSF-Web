#!/usr/bin/env python3
"""Generate import bridge stubs for every Driver.exe import not hand-implemented.

Each stub is real 32-bit stdcall machine code: push caller RA, push name ->
call missing_api -> add esp,8 -> ret <argbytes>.  The RA tells us which game
instruction called the stub, which is what we need to fix boot crashes.  Correct arity keeps the caller's stack intact,
so execution continues instead of drifting.
"""
import re, sys

IMPORTS = 'imports_full.txt'
SRC = 'peloader.c'
OUT = 'imports_gen.h'

# stdcall argument byte counts. Anything absent defaults to 0 (cdecl/correct for
# zero-arg calls) and is reported so it can be fixed when it shows up.
ARITY = {
 # SHLWAPI
 'PathUnquoteSpacesW':4,'PathUnquoteSpacesA':4,'PathRemoveArgsA':4,
 'PathRemoveFileSpecA':4,'PathStripPathA':4,'PathRemoveBackslashA':4,'PathAddBackslashA':4,
 # KERNEL32
 'GetUserDefaultLCID':0,'GetStringTypeA':20,'GetLocaleInfoA':16,'GetTimeZoneInformation':4,
 'SetStdHandle':8,'GetEnvironmentStringsW':0,'FreeEnvironmentStringsW':4,
 'GetEnvironmentStrings':0,'FreeEnvironmentStringsA':4,'GetFullPathNameA':16,
 'CompareStringW':24,'CompareStringA':24,'GetConsoleCP':0,'SetHandleCount':4,
 'IsValidCodePage':4,'GetOEMCP':0,'GetACP':0,'HeapCreate':12,'EnumSystemLocalesA':8,
 'GetStringTypeW':16,'GetCPInfo':8,'LCMapStringW':24,'LCMapStringA':24,
 'LocalFileTimeToFileTime':8,'SetFileTime':16,'GetConsoleMode':8,'SetConsoleMode':8,
 'ReadConsoleInputA':16,'GetDriveTypeA':4,'FileTimeToLocalFileTime':8,
 'HeapReAlloc':16,'IsValidLocale':8,'GetLocaleInfoW':16,'WriteConsoleA':20,
 'GetConsoleOutputCP':0,'WriteConsoleW':20,'CreateFileW':28,'SetEndOfFile':4,
 'WaitForMultipleObjects':16,'ResetEvent':4,'GlobalAlloc':8,'GetEnvironmentVariableA':12,
 'FormatMessageA':28,'SetThreadAffinityMask':8,'SetEnvironmentVariableA':8,
 'CreateEventW':16,'WaitForMultipleObjectsEx':20,'DebugBreak':0,'GetThreadPriority':4,
 'SetThreadIdealProcessor':8,'GetExitCodeThread':8,'SleepEx':8,'DisconnectNamedPipe':4,
 'InterlockedCompareExchange':12,'GetQueuedCompletionStatus':20,'CreateIoCompletionPort':16,
 'IsDebuggerPresent':0,'SetConsoleCtrlHandler':8,'SetThreadPriorityBoost':8,'SuspendThread':4,
 'RaiseException':16,'TryEnterCriticalSection':4,'FlushFileBuffers':4,'CopyFileA':12,
 'SetFileAttributesA':8,'GetFileAttributesA':4,'OpenThread':12,'SwitchToThread':0,
 'GetLogicalDriveStringsA':8,'FlushConsoleInputBuffer':4,'LoadLibraryA':4,'GetStdHandle':4,
 'GetFileType':4,'ExpandEnvironmentStringsA':12,'GetSystemInfo':4,'GetFileAttributesExA':12,
 'MultiByteToWideChar':24,'WideCharToMultiByte':32,'CreateProcessA':40,
 'WaitForSingleObject':8,'GetComputerNameA':8,'ExitThread':4,'CreateEventA':16,
 'CreateThread':24,'InitializeCriticalSectionAndSpinCount':8,'LockResource':4,
 'SizeofResource':8,'LoadResource':8,'FindResourceA':12,'lstrcpyW':8,
 'SetCurrentDirectoryA':4,'GetCurrentDirectoryA':8,'CreateDirectoryA':8,'GetVersionExA':4,
 'FindClose':4,'FindNextFileA':8,'FindFirstFileA':8,'GetFileTime':16,'CreateFileA':28,
 'GetSystemTime':4,'GetLocalTime':4,'VirtualQuery':12,'GetThreadTimes':20,
 'GetProcessTimes':20,'ReleaseSemaphore':12,'CreateSemaphoreA':16,'SetThreadPriority':8,
 'OutputDebugStringA':4,'ReadFile':20,'WriteFile':20,'GetFileSizeEx':8,
 'GetOverlappedResult':16,'DeleteFileA':4,'MoveFileA':8,'RemoveDirectoryA':4,
 'TerminateProcess':8,'GlobalFree':4,'GlobalMemoryStatus':4,'LocalFree':4,
 'SystemTimeToFileTime':8,'GetFileAttributesW':4,'ExpandEnvironmentStringsW':12,
 'ResumeThread':4,'SetFilePointer':16,'FileTimeToSystemTime':8,
 'CloseHandle':4,'SetEvent':4,'GetCurrentThread':0,'UnhandledExceptionFilter':4,'GetModuleFileNameW':12,
 # USER32
 'UnregisterClassA':8,'SetWindowLongA':12,'SetWindowPos':28,'SetRect':20,
 'DefWindowProcA':16,'MonitorFromRect':8,'GetMonitorInfoA':8,'AdjustWindowRect':12,
 'ClientToScreen':8,'ClipCursor':4,'CharLowerBuffW':8,'CharUpperBuffW':8,
 'GetDesktopWindow':0,'GetProcessWindowStation':0,'GetUserObjectInformationW':20,
 'GetSystemMetrics':4,'LoadIconA':8,'RegisterClassA':4,'CreateWindowExA':48,
 'UpdateWindow':4,'DestroyWindow':4,'PeekMessageA':20,'GetMessageA':16,
 'TranslateMessage':4,'DispatchMessageA':4,'GetKeyboardState':4,'keybd_event':16,
 'GetClientRect':8,'SetCursor':4,'GetWindowLongA':8,'GetParent':4,
 'GetForegroundWindow':0,'GetActiveWindow':0,'ShowWindow':8,'SetForegroundWindow':4,
 'BringWindowToTop':4,'wsprintfW':0,'GetKeyboardLayoutList':8,'MessageBoxA':16,
 'GetAsyncKeyState':4,'ScreenToClient':8,'GetCursorPos':4,'PostQuitMessage':4,
 # ADVAPI32
 'ReportEventA':36,'GetUserNameA':8,'RegQueryValueExA':24,'RegOpenKeyExA':20,
 'DeregisterEventSource':4,'RegisterEventSourceA':8,
 # SHELL32
 'CommandLineToArgvW':8,'SHGetPathFromIDListA':8,'ShellExecuteA':24,
 'SHGetSpecialFolderPathA':16,'ShellExecuteW':24,'SHGetFolderPathA':20,
 # ole32 / OLEAUT32
 'CoCreateInstance':20,'CoSetProxyBlanket':32,'CoUninitialize':0,'CoInitialize':4,
 'CoInitializeEx':8,
 # imagehlp
 'SymGetModuleBase':8,'SymFunctionTableAccess':8,'StackWalk':36,'SymGetLineFromAddr':16,
 'SymGetSymFromAddr':16,'UnDecorateSymbolName':16,'SymGetOptions':0,'SymSetOptions':4,
 'SymInitialize':12,'SymCleanup':4,'SymGetModuleInfo':12,
 # WINMM
 'mmioCreateChunk':12,'mmioSeek':12,'mmioSetInfo':12,'mmioAdvance':12,'mmioGetInfo':12,
 'mmioClose':8,'mmioOpenA':12,'timeGetTime':0,'mmioRead':12,'mmioAscend':12,
 'mmioWrite':12,'mmioDescend':16,
 # dbghelp
 'MiniDumpWriteDump':20,
 # WS2_32 (named)
 'getnameinfo':28,'getaddrinfo':16,'freeaddrinfo':4,'WSACloseEvent':4,'WSACreateEvent':0,
 'WSAIoctl':36,'WSARecvFrom':36,'WSASendTo':36,'WSASocketA':24,
 'WSAWaitForMultipleEvents':20,'WSAGetOverlappedResult':20,'WSAResetEvent':4,
 # WINHTTP
 'WinHttpConnect':16,'WinHttpSendRequest':28,'WinHttpReadData':16,
 'WinHttpQueryDataAvailable':8,'WinHttpCrackUrl':16,'WinHttpQueryHeaders':24,
 'WinHttpSetOption':16,'WinHttpGetIEProxyConfigForCurrentUser':4,
 'WinHttpOpenRequest':32,'WinHttpSetStatusCallback':16,'WinHttpAddRequestHeaders':16,
 'WinHttpCloseHandle':4,'WinHttpOpen':20,'WinHttpSetTimeouts':20,
 'WinHttpReceiveResponse':8,'WinHttpWriteData':16,
 # IPHLPAPI
 'GetAdaptersInfo':8,'GetAdaptersAddresses':20,'GetIfEntry':4,'GetBestInterface':8,
 # WININET
 'InternetSetCookieExA':20,'InternetGetCookieExA':20,
 # ordinal-only exports
 'XINPUT1_3.dll|#1':12,'XINPUT1_3.dll|#2':8,'XINPUT1_3.dll|#3':8,'XINPUT1_3.dll|#4':12,
 'DSOUND.dll|#11':12,'DSOUND.dll|#12':8,
 'OLEAUT32.dll|#2':4,'OLEAUT32.dll|#6':4,
 'SHELL32.dll|#155':24,
 'WS2_32.dll|#1':12,'WS2_32.dll|#2':12,'WS2_32.dll|#3':4,'WS2_32.dll|#4':12,
 'WS2_32.dll|#5':12,'WS2_32.dll|#6':12,'WS2_32.dll|#7':20,'WS2_32.dll|#8':4,
 'WS2_32.dll|#9':4,'WS2_32.dll|#10':12,'WS2_32.dll|#11':4,'WS2_32.dll|#12':4,
 'WS2_32.dll|#13':8,'WS2_32.dll|#14':4,'WS2_32.dll|#15':4,'WS2_32.dll|#16':16,
 'WS2_32.dll|#17':24,'WS2_32.dll|#18':20,'WS2_32.dll|#19':16,'WS2_32.dll|#20':24,
 'WS2_32.dll|#21':20,'WS2_32.dll|#22':8,'WS2_32.dll|#23':12,
 'WS2_32.dll|#51':12,'WS2_32.dll|#52':4,'WS2_32.dll|#57':8,
 'WS2_32.dll|#111':0,'WS2_32.dll|#112':4,'WS2_32.dll|#115':8,'WS2_32.dll|#116':0,
 'WS2_32.dll|#151':8,
}

# Names already implemented by hand in peloader.c (EXPORT(X,...) / direct impls).
src = '\n'.join(open(path).read() for path in
                (SRC, 'effect.inc', 'movies.inc', 'find_files.inc'))
hand = set(re.findall(r'EXPORT\((\w+),', src))
hand.discard('name'); hand.discard('ret')

rows, unknown = [], []
seen = set()
for line in open(IMPORTS):
    dll, name = line.rstrip('\n').split('|', 1)
    if name in hand or (dll, name) in seen:
        continue
    seen.add((dll, name))
    key = '%s|%s' % (dll, name)
    ar = ARITY.get(key, ARITY.get(name))
    if ar is None:
        ar = 0
        unknown.append(key)
    rows.append((key, name, ar))

out = ['/* AUTO-GENERATED by gen_imports.py — do not edit. */',
       '#define GENSTUB(N, bytes, text) \\',
       '  const char genstr_##N[] = text; \\',
       '  extern void genstub_##N(void); \\',
       '  __asm__(".text\\n.globl genstub_" #N "\\n.type genstub_" #N ", @function\\n" \\',
       '          "genstub_" #N ":\\n push (%esp)\\n push $genstr_" #N "\\n call missing_api\\n" \\',
       '          " add $8, %esp\\n ret $" #bytes "\\n.size genstub_" #N ", .-genstub_" #N "\\n");']
for i, (key, name, ar) in enumerate(rows):
    esc = name.replace('\\', '\\\\').replace('"', '\\"')
    out.append('GENSTUB(%d, %d, "%s")' % (i, ar, esc))
out.append('')
out.append('/* hand-written implementations, looked up by their import name */')
out.append('static Bind g_hand_imports[] = {')
for h in sorted(hand):
    out.append('    {"%s",(void*)%s},' % (h, h))
out.append('    {0,0}')
out.append('};')
out.append('')
out.append('static Bind g_gen_imports[] = {')
for i, (key, name, ar) in enumerate(rows):
    esc = key.replace('\\', '\\\\').replace('"', '\\"')
    out.append('    {"%s",(void*)genstub_%d},' % (esc, i))
out.append('    {0,0}')
out.append('};')
open(OUT, 'w').write('\n'.join(out) + '\n')
print('generated %d stubs -> %s' % (len(rows), OUT))
if unknown:
    print('  %d stubs default to ret 0 (arity unknown: network/ordinal/Bink/Uplay)' % len(unknown))
