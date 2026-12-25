; Remove URL protocol keys installed by SnapmakerURLProtocols_install.nsh
SetRegView 64
DeleteRegKey HKLM "Software\Classes\snapmaker-orca-insiders"
DeleteRegKey HKLM "Software\Classes\Snapmaker_Orca_Insiders"
DeleteRegKey HKCU "Software\Classes\snapmaker-orca-insiders"
DeleteRegKey HKCU "Software\Classes\Snapmaker_Orca_Insiders"
SetRegView 32
