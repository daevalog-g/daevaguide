; 데바가이드 설치파일 (Inno Setup) — build_daevaguide.py 가 부름
; - 설치 위치: 사용자 폴더 (AppData\Local\Programs\DAEVA GUIDE) — 설정·기록이 exe 옆에 생기므로 Program Files 는 안 씀
; - 지울 때 설정·기록은 남김 → 새 버전을 설치해도 이어짐
; - Npcap 은 넣을 수 없음(무료판 재배포 금지) → 없으면 안내하고 다운로드 페이지 열기

#ifndef AppVer
  #define AppVer "1.0.0"
#endif
#ifndef AppTitle
  #define AppTitle "DAEVA GUIDE"
#endif
#ifndef IdTail
  #define IdTail "0001"
#endif
#ifndef Exe
  #error Exe 경로를 /DExe= 로 넘겨 주세요
#endif

[Setup]
AppId={{3F7A9D51-2C84-4B6E-8E15-DAE4601D{#IdTail}}
AppName={#AppTitle}
AppVersion={#AppVer}
AppVerName={#AppTitle} {#AppVer}
AppPublisher=DAEVA GUIDE
DefaultDirName={localappdata}\Programs\{#AppTitle}
DefaultGroupName={#AppTitle}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=DAEVA-GUIDE-Setup-{#AppVer}
SetupIconFile=daevaguide.ico
UninstallDisplayIcon={app}\DAEVA GUIDE.exe
UninstallDisplayName={#AppTitle}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "바탕화면에 바로가기 만들기"; GroupDescription: "바로가기:"

[Files]
Source: "{#Exe}"; DestDir: "{app}"; DestName: "DAEVA GUIDE.exe"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppTitle}"; Filename: "{app}\DAEVA GUIDE.exe"
Name: "{group}\{#AppTitle} 제거"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppTitle}"; Filename: "{app}\DAEVA GUIDE.exe"; Tasks: desktopicon

[Registry]
; 홈페이지의 "데바가이드 열기" (daevaguide:코드) → 데바가이드를 켜고 그 세팅을 가져올지 물어봄
Root: HKCU; Subkey: "Software\Classes\daevaguide"; ValueType: string; ValueData: "URL:DAEVA GUIDE"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\daevaguide"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\daevaguide\shell\open\command"; ValueType: string; ValueData: """{app}\DAEVA GUIDE.exe"" ""%1"""

[Run]
; 관리자 권한이 필요한 프로그램이라 shellexec 로 실행 (관리자 확인 창이 뜸)
Filename: "{app}\DAEVA GUIDE.exe"; Description: "DAEVA GUIDE 실행"; Flags: postinstall nowait skipifsilent shellexec
; 프로그램 안 "업데이트" 버튼으로 설치할 때(/UPDATE): 조용히 설치한 뒤 다시 켬
Filename: "{app}\DAEVA GUIDE.exe"; Flags: nowait shellexec; Check: IsUpdate

[Code]
function IsUpdate: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/UPDATE') = 0 then
      Result := True;
end;

function NpcapInstalled: Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\Npcap\wpcap.dll')) or
            RegKeyExists(HKLM, 'SOFTWARE\Npcap') or RegKeyExists(HKLM, 'SOFTWARE\WOW6432Node\Npcap');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if (CurStep = ssPostInstall) and not NpcapInstalled then
    if SuppressibleMsgBox('DAEVA GUIDE 가 게임을 읽으려면 Npcap 이 필요해요.' + #13#10 +
              '아직 설치돼 있지 않아요.' + #13#10#13#10 +
              'Npcap 다운로드 페이지를 열까요?' + #13#10 +
              '(설치할 때 "WinPcap API-compatible Mode" 를 체크해 주세요)',
              mbConfirmation, MB_YESNO, IDNO) = IDYES then
      ShellExec('open', 'https://npcap.com/#download', '', '', SW_SHOWNORMAL, ewNoWait, Code);
end;
