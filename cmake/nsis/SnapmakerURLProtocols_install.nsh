; Machine-wide URL protocol registration (mirrors macOS CFBundleURLSchemes).
; Included by CPack-generated NSIS installer via CPACK_NSIS_INSTALL_SCRIPT.
; On 64-bit Windows, 32-bit NSIS must use the 64-bit registry view so the 64-bit app sees these keys.
SetRegView 64

WriteRegStr HKLM "Software\Classes\snapmaker-orca-insiders" "" "URL:Snapmaker Orca Insiders"
WriteRegStr HKLM "Software\Classes\snapmaker-orca-insiders" "URL Protocol" ""
WriteRegStr HKLM "Software\Classes\snapmaker-orca-insiders\shell\open\command" "" '"$INSTDIR\snapmaker-orca-insiders.exe" "%1"'

WriteRegStr HKLM "Software\Classes\Snapmaker_Orca_Insiders" "" "URL:Snapmaker Orca Insiders"
WriteRegStr HKLM "Software\Classes\Snapmaker_Orca_Insiders" "URL Protocol" ""
WriteRegStr HKLM "Software\Classes\Snapmaker_Orca_Insiders\shell\open\command" "" '"$INSTDIR\snapmaker-orca-insiders.exe" "%1"'

SetRegView 32
