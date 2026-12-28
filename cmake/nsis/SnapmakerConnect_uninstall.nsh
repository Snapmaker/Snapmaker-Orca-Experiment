; Wait for the connect CLI to release its executable after the installer has
; force-terminated it. Exact installed paths are checked for compatibility.
Push $R0
StrCpy $R0 40

SnapmakerConnectUninstall_wait:
@SNAPMAKER_LEGACY_CONNECTION_DELETE@
  Delete "$INSTDIR\resources\@SNAPMAKER_CONTROL_CLI_PREFIX@_windows_x64.exe"
  Delete "$INSTDIR\resources\@SNAPMAKER_CONTROL_CLI_PREFIX@_windows_arm64.exe"
@SNAPMAKER_LEGACY_CONNECTION_CHECK@
  IfFileExists "$INSTDIR\resources\@SNAPMAKER_CONTROL_CLI_PREFIX@_windows_x64.exe" SnapmakerConnectUninstall_retry
  IfFileExists "$INSTDIR\resources\@SNAPMAKER_CONTROL_CLI_PREFIX@_windows_arm64.exe" SnapmakerConnectUninstall_retry
  Goto SnapmakerConnectUninstall_done

SnapmakerConnectUninstall_retry:
  Sleep 1000
  IntOp $R0 $R0 - 1
  IntCmp $R0 0 SnapmakerConnectUninstall_timeout SnapmakerConnectUninstall_timeout SnapmakerConnectUninstall_wait

SnapmakerConnectUninstall_timeout:
  IfSilent SnapmakerConnectUninstall_silent SnapmakerConnectUninstall_failed
SnapmakerConnectUninstall_silent:
  SetErrorLevel 8
  Abort
SnapmakerConnectUninstall_failed:
  MessageBox MB_OK|MB_ICONSTOP "The Snapmaker Connect executable is still locked.$\nMake sure @SLIC3R_APP_NAME@ is closed, check antivirus or indexing software, then run the uninstaller again."
  Abort

SnapmakerConnectUninstall_done:
ClearErrors
Pop $R0
