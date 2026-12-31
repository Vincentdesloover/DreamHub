param(
 [Parameter(Mandatory=$true)][string]$OldSetup,
 [Parameter(Mandatory=$true)][string]$NewSetup,
 [Parameter(Mandatory=$true)][string]$NewSetupSHA,
 [Parameter(Mandatory=$true)][string]$ExpectedNewExeSHA,
 [Parameter(Mandatory=$true)][string]$ReportDir
)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
if($env:OS -ne 'Windows_NT' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:ANIMYOU_WINDOWS_QUALIFICATION -ne '1' -or -not [Environment]::Is64BitProcess){throw 'Real disposable Windows x64 hosted runner required'}
Add-Type -AssemblyName System.Drawing,System.Windows.Forms,UIAutomationClient,UIAutomationTypes,WindowsBase
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class HubUiNative {
 [StructLayout(LayoutKind.Sequential)] public struct Rect { public int Left,Top,Right,Bottom; }
 [StructLayout(LayoutKind.Sequential)] public struct Point { public int X,Y; }
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr hwnd);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hwnd);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
 [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr hwnd,out Rect r);
 [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr hwnd,ref Point p);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hwnd);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hwnd,int cmd);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd,IntPtr dc,uint flags);
 [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
 [DllImport("user32.dll")] public static extern void mouse_event(uint flags,uint dx,uint dy,uint data,UIntPtr extra);
}
'@
[void][HubUiNative]::SetProcessDPIAware()
$OldSetup=(Resolve-Path $OldSetup).Path
$NewSetup=(Resolve-Path $NewSetup).Path
$ReportDir=[IO.Path]::GetFullPath($ReportDir)
New-Item -ItemType Directory -Force -Path $ReportDir|Out-Null
$reportPath=Join-Path $ReportDir 'hub-native-catalog-qualification.json'
$r=[ordered]@{
 schema=1;status='failed_or_incomplete';actual_windows=$true;catalog_count=0;offline_retained=$false
 offline_installer_hidden=$false;bitmap_installed_from_ui=$false;vector_installed_from_ui=$false
 preferences_preserved=$false;favorite_preserved=$false;upgrade_exact=$false
 managed_uninstalled_from_ui=$false;hub_uninstalled=$false;witnesses_preserved=$false
 official_index_sequence=$null;setup_sha256=$null;exe_sha256=$null;old_setup_sha256=$null;old_exe_sha256=$null
 bitmap_exe_sha256=$null;vector_exe_sha256=$null
 installed_exe_artifact_sha256=$null;checks=@();screenshots=@();menu_open_methods=@();error=$null;ui_method='Windows UI Automation and actual HWND client captures, no debugger'
}
function Save-Report { $r|ConvertTo-Json -Depth 10|Set-Content -Encoding utf8 $reportPath }
function Check([string]$s){$r.checks+= $s;Save-Report;Write-Host "PASS $s"}
function Sha([string]$p){return (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant()}
function Need([bool]$ok,[string]$why){if(-not $ok){throw $why}}
function Wait-Until([scriptblock]$condition,[string]$what,[int]$seconds=50){
 $watch=[Diagnostics.Stopwatch]::StartNew()
 do {if(& $condition){return};Start-Sleep -Milliseconds 500}while($watch.Elapsed.TotalSeconds -lt $seconds)
 throw "Timed out: $what"
}
function Run-Installer([string]$setup,[string]$install){
 $p=Start-Process -FilePath $setup -ArgumentList @('/S',"/D=$install") -PassThru -Wait
 Need ($p.ExitCode -eq 0) 'NSIS installer exit not zero'
}
$install=Join-Path $env:RUNNER_TEMP 'AY-DreamHub-V0901-UI'
$webProfile=Join-Path $env:RUNNER_TEMP 'AY-DreamHub-V0901-WebView2'
$prefDir=Join-Path $env:APPDATA 'com.animyou.dreamhub'
$localDir=Join-Path $env:LOCALAPPDATA 'com.animyou.dreamhub'
$pref=Join-Path $prefDir 'native-prefs.json'
$exe=Join-Path $install 'DreamHub.exe'
$docDir=Join-Path $env:RUNNER_TEMP 'AY-DreamHub-V0901-SyntheticProjects'
$doc=Join-Path $docDir 'preserve.project'
$prefWitness=Join-Path $prefDir 'qualification-preserve.json'
$script:hubProcess=$null
$script:expectedTitle='DreamHub V0.90*'
function Start-Hub([bool]$offline){
 $psi=New-Object Diagnostics.ProcessStartInfo
 $psi.FileName=$exe;$psi.WorkingDirectory=$install;$psi.UseShellExecute=$false
 $psi.EnvironmentVariables['WEBVIEW2_USER_DATA_FOLDER']=$webProfile
 foreach($k in @('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER','WEBVIEW2_WAIT_FOR_SCRIPT_DEBUGGER')){
  $v=$psi.EnvironmentVariables[$k]
  if($v -and ($k -ne 'WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS' -or $v -match 'remote-debugging')){throw 'Unexpected inherited debug setting'}
 }
 if($offline){
  # Process-only failed proxy: no global firewall, network policy or signature bypass.
  foreach($k in @('ALL_PROXY','HTTPS_PROXY','HTTP_PROXY')){$psi.EnvironmentVariables[$k]='http://127.0.0.1:1'}
  $psi.EnvironmentVariables['NO_PROXY']=''
 }
 $script:hubProcess=[Diagnostics.Process]::Start($psi)
 if($null -eq $script:hubProcess){throw 'Native Hub process did not start'}
}
function Stop-Hub {
 if($script:hubProcess -and -not $script:hubProcess.HasExited){
  [void]$script:hubProcess.CloseMainWindow()
  if(-not $script:hubProcess.WaitForExit(15000)){
   $script:hubProcess.Kill();[void]$script:hubProcess.WaitForExit(5000);throw 'Hub did not close normally'
  }
 }
 $script:hubProcess=$null
}
function Handle {
 if(-not $script:hubProcess -or $script:hubProcess.HasExited){throw 'Actual Hub host exited'}
 $p=Get-Process -Id $script:hubProcess.Id -ErrorAction Stop
 $h=$p.MainWindowHandle
 if($h -eq [IntPtr]::Zero -or $p.MainWindowTitle -notlike $script:expectedTitle){return [IntPtr]::Zero}
 Need (([IO.Path]::GetFullPath($p.Path)).Equals([IO.Path]::GetFullPath($exe),[StringComparison]::OrdinalIgnoreCase)) 'Wrong native host executable path'
 [uint32]$owner=0
 [void][HubUiNative]::GetWindowThreadProcessId($h,[ref]$owner)
 Need ($owner -eq $p.Id -and [HubUiNative]::IsWindow($h) -and [HubUiNative]::IsWindowVisible($h)) 'Actual HWND owner or visibility invalid'
 return $h
}
function Root {
 $h=Handle;if($h -eq [IntPtr]::Zero){return $null}
 return [System.Windows.Automation.AutomationElement]::FromHandle($h)
}
function Find-Named([string]$name,[string]$type='',[bool]$partial=$false,[bool]$enabled=$false,[bool]$unique=$false){
 $root=Root;if($null -eq $root){return $null}
 if($partial){$condition=[System.Windows.Automation.Condition]::TrueCondition}else{
  $condition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$name,[System.Windows.Automation.PropertyConditionFlags]::IgnoreCase)
 }
 $nodes=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)
 $matched=$null
 foreach($element in $nodes){
  try{
   $cur=$element.Current
   if($cur.IsOffscreen -or ($enabled -and -not $cur.IsEnabled)){continue}
   if($type -and $cur.ControlType.ProgrammaticName -ne "ControlType.$type"){continue}
   if($partial -and ([string]$cur.Name).IndexOf($name,[StringComparison]::OrdinalIgnoreCase) -lt 0){continue}
   if(-not $unique){return $element}
   if($null -ne $matched){return $null}
   $matched=$element
  }catch{}
 }
 return $matched
}
function Wait-Named([string]$name,[string]$type='',[int]$seconds=45,[bool]$partial=$false){
 $watch=[Diagnostics.Stopwatch]::StartNew()
 do{
  try{$found=Find-Named $name $type $partial;if($null -ne $found){return $found}}catch{if($script:hubProcess.HasExited){throw}}
  Start-Sleep -Milliseconds 500
 }while($watch.Elapsed.TotalSeconds -lt $seconds)
 throw "UI Automation did not expose required visible control: $name"
}
function Front {
 $h=Handle;Need ($h -ne [IntPtr]::Zero) 'Native Hub window missing'
 if([HubUiNative]::GetForegroundWindow() -ne $h){
  [void][HubUiNative]::ShowWindow($h,5)
  [void][HubUiNative]::SetForegroundWindow($h)
 }
 if([HubUiNative]::GetForegroundWindow() -ne $h){
  $shell=New-Object -ComObject WScript.Shell;[void]$shell.AppActivate($script:hubProcess.Id)
 }
 Start-Sleep -Milliseconds 100
 Need ([HubUiNative]::GetForegroundWindow() -eq $h) 'Cannot safely focus the isolated native Hub window'
 return $h
}
# Focus/load and nativeCall deliberately disable and replace card DOM controls.
# Wait for two successive actual ready observations; reacquire after focus/capture.
# No retry of an invocation or physical click: actions happen at most once.
function Wait-EnabledNamed([string]$name,[string]$type='',[int]$seconds=90,[string]$card='',[string]$dialog=''){
 $watch=[Diagnostics.Stopwatch]::StartNew()
 $readyOnce=$false
 do{
  try{
   $scopeOk=(-not $card) -or (($null -ne (Find-Named '1 application')) -and ($null -ne (Find-Named $card 'Text')))
   if($dialog){$scopeOk=$scopeOk -and ($null -ne (Find-Named $dialog))}
   $candidate=$null
   if($scopeOk){$candidate=Find-Named $name $type $false $true $true}
   if($null -ne $candidate -and $candidate.Current.IsEnabled -and -not $candidate.Current.IsOffscreen){
    if($readyOnce){return $candidate}
    $readyOnce=$true
   }else{$readyOnce=$false}
  }catch{
   if($script:hubProcess.HasExited){throw}
   $readyOnce=$false
  }
  Start-Sleep -Milliseconds 350
 }while($watch.Elapsed.TotalSeconds -lt $seconds)
 throw "No unique visible enabled actual UI control within bounded wait: $name (card=$card)"
}
function Click-Control([string]$name,[string]$type='',[string]$card='',[int]$seconds=90,[string]$dialog=''){
 $h=Front
 $element=Wait-EnabledNamed $name $type $seconds $card $dialog
 Invoke-VerifiedElement $element $h
}
function Invoke-VerifiedElement([System.Windows.Automation.AutomationElement]$element,[IntPtr]$h){
 Need ($element.Current.IsEnabled -and -not $element.Current.IsOffscreen) 'Actual UI control became disabled or not visible before action'
 Need ([HubUiNative]::GetForegroundWindow() -eq $h -and (Handle) -eq $h) 'Actual Hub lost focus before action'
 $p=$null
 if($element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$p)){
  ([System.Windows.Automation.InvokePattern]$p).Invoke();return
 }
 # Physical click only on a visible accessible control inside verified foreground client.
 $b=$element.Current.BoundingRectangle
 $point=New-Object HubUiNative+Point;$rect=New-Object HubUiNative+Rect
 Need ([HubUiNative]::GetClientRect($h,[ref]$rect) -and [HubUiNative]::ClientToScreen($h,[ref]$point)) 'Cannot determine actual client rectangle'
 $x=[int]($b.Left+$b.Width/2);$y=[int]($b.Top+$b.Height/2)
 Need ($x -ge $point.X -and $x -lt ($point.X+$rect.Right) -and $y -ge $point.Y -and $y -lt ($point.Y+$rect.Bottom) -and [HubUiNative]::GetForegroundWindow() -eq $h) 'Refusing click outside actual native Hub client'
 [void][HubUiNative]::SetCursorPos($x,$y);[HubUiNative]::mouse_event(2,0,0,0,[UIntPtr]::Zero);[HubUiNative]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
}
function Search([string]$query){
 # Vector also matches AniToon description; the preserved VectorLab alias is unique.
 if($query -eq 'Vector'){$query='VectorLab'}
 $h=Front;$field=Wait-EnabledNamed 'Rechercher une application' 'Edit';$field.SetFocus()
 [System.Windows.Forms.SendKeys]::SendWait('^a{BACKSPACE}')
 if($query){[System.Windows.Forms.SendKeys]::SendWait($query)}
 Start-Sleep -Milliseconds 150
}
function Capture-Client([string]$name){
 $h=Handle;Need ($h -ne [IntPtr]::Zero) 'Native Hub HWND unavailable for screenshot'
 try{[void](Front)}catch{} # PrintWindow remains strictly scoped when foreground is unavailable.
 $rect=New-Object HubUiNative+Rect;$pt=New-Object HubUiNative+Point
 Need ([HubUiNative]::GetClientRect($h,[ref]$rect) -and [HubUiNative]::ClientToScreen($h,[ref]$pt)) 'Native client geometry unavailable'
 $w=$rect.Right-$rect.Left;$height=$rect.Bottom-$rect.Top
 Need ($w -ge 600 -and $height -ge 400 -and $w*$height -lt 8500000) 'Invalid client dimensions'
 $bitmap=[Drawing.Bitmap]::new($w,$height);$graphics=[Drawing.Graphics]::FromImage($bitmap)
 try{
  $vr=[Windows.Forms.SystemInformation]::VirtualScreen
  $method='foreground_client'
  if([HubUiNative]::GetForegroundWindow() -eq $h -and $pt.X -ge $vr.Left -and $pt.Y -ge $vr.Top -and $pt.X+$w -le $vr.Right -and $pt.Y+$height -le $vr.Bottom){
   $graphics.CopyFromScreen($pt.X,$pt.Y,0,0,[Drawing.Size]::new($w,$height))
   Need ([HubUiNative]::GetForegroundWindow() -eq $h -and (Handle) -eq $h) 'Foreground changed during screenshot'
  }else{
   $method='print_client';$dc=$graphics.GetHdc()
   try{Need ([HubUiNative]::PrintWindow($h,$dc,3)) 'Native client screenshot unavailable'}finally{$graphics.ReleaseHdc($dc)}
  }
  $samples=@{}
  for($x=0;$x -lt $w;$x+=[Math]::Max(1,[int]($w/20))){
   for($y=0;$y -lt $height;$y+=[Math]::Max(1,[int]($height/20))){$samples[$bitmap.GetPixel($x,$y).ToArgb()]=$true}
  }
  Need ($samples.Count -gt 6) 'Blank or unverified native screenshot, not a visual pass'
  $shot=Join-Path $ReportDir ("hub-"+$name+".png")
  $bitmap.Save($shot,[Drawing.Imaging.ImageFormat]::Png)
  $r.screenshots+= [ordered]@{name=$name;file=[IO.Path]::GetFileName($shot);sha256=Sha $shot;method=$method;width=$w;height=$height}
  Save-Report
 }finally{$graphics.Dispose();$bitmap.Dispose()}
}
function State {
 try {return (Get-Content -LiteralPath (Join-Path $script:store 'state.json') -Raw|ConvertFrom-Json)}catch{return $null}
}
function App-State([string]$app) {
 $s=State
 if($s -and $s.active){return $s.active.PSObject.Properties[$app].Value}
 return $null
}
function Install-App-Through-Ui([string]$name,[string]$app,[string]$expectedExe,[string]$expectedPackage){
 Search $name;[void](Wait-Named '1 application');[void](Wait-Named $name)
 [void](Wait-EnabledNamed 'Installer Windows' 'Button' 100 $name)
 Capture-Client "$app-available"
 Click-Control 'Installer Windows' 'Button' $name 100
 Wait-Until { $null -ne (App-State $app) } "$app installed by actual UI action" 360
 $row=App-State $app
 Need ($row.app -eq $app -and $row.version -eq '0.0.3' -and $row.channel -eq 'stable') 'Wrong signed app version'
 Need ($row.package_sha256 -eq $expectedPackage) 'Signed installation package bytes differ from previously qualified release'
 $dir=Join-Path (Join-Path (Join-Path $script:store 'versions') $app) ($row.version+'-'+$row.package_sha256.Substring(0,16))
 $installed=Join-Path $dir $row.executable
 Need ((Sha $installed) -eq $expectedExe) 'Installed app PE differs from exact qualified payload'
 Need (Test-Path (Join-Path (Join-Path $script:store 'receipts') ($row.package_sha256+'.json'))) 'Signed installation receipt missing'
 [void](Wait-EnabledNamed 'Ouvrir Windows' 'Button' 90 $name)
 Capture-Client "$app-installed"
 $r[$app+'_exe_sha256']=Sha $installed
 $r[$app+'_installed_from_ui']=$true
 Check "actual $name Windows UI install, exact native PE and signed receipt"
}
# Windows PowerShell 5.1 can decode BOM-less UTF-8 as ANSI. Keep selectors ASCII in
# source and construct the exact French Unicode labels; no match is relaxed.
# A native focus/refresh can replace the cards and close their transient menu.
# Open the actual focused Options button by keyboard (the same UI as a click).
# Once the exact menu item exists, act immediately without bringing the window
# to the foreground again or waiting for a second (possibly stale) menu snapshot.
function Activate-UninstallMenu([string]$name){
 $h=Front
 $label='D'+[char]0x00e9+'sinstaller'
 $triggerName="Options de $name"
 [void](Wait-EnabledNamed 'Ouvrir Windows' 'Button' 60 $name)
 $watch=[Diagnostics.Stopwatch]::StartNew()
 $opens=0
 do{
  Need ([HubUiNative]::GetForegroundWindow() -eq $h -and (Handle) -eq $h) 'Actual Hub lost focus during transient menu interaction'
  Need ($null -ne (Find-Named '1 application') -and $null -ne (Find-Named $name 'Text')) 'Wrong card while opening actual uninstall menu'
  $item=Find-Named $label '' $false $true $true
  if($null -ne $item){
   $r.menu_open_methods+= [ordered]@{card=$name;method='actual focused Options button and exact visible menu item';open_attempts=$opens}
   Invoke-VerifiedElement $item $h
   Save-Report
   return
  }
  # Reopening an absent menu is harmless; never retry the uninstall action.
  if($null -ne (Find-Named 'Historique / Restaurer') -or $null -ne (Find-Named $label)){
   Start-Sleep -Milliseconds 100;continue
  }
  if($opens -ge 3){break}
  $trigger=Wait-EnabledNamed $triggerName 'Button' 20 $name
  $trigger.SetFocus()
  Need ($trigger.Current.HasKeyboardFocus -and $trigger.Current.IsEnabled -and [HubUiNative]::GetForegroundWindow() -eq $h) 'Cannot safely focus the actual card Options button'
  [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
  $opens++
  # Poll promptly for two seconds without focus changes or screenshots.
  $menuWatch=[Diagnostics.Stopwatch]::StartNew()
  do{
   Need ([HubUiNative]::GetForegroundWindow() -eq $h -and (Handle) -eq $h) 'Actual Hub lost focus during menu'
   $item=Find-Named $label '' $false $true $true
   if($null -ne $item){
    Need ($null -ne (Find-Named '1 application') -and $null -ne (Find-Named $name 'Text')) 'Wrong card while invoking actual uninstall menu'
    $r.menu_open_methods+= [ordered]@{card=$name;method='actual focused Options button and exact visible menu item';open_attempts=$opens}
    Invoke-VerifiedElement $item $h
    Save-Report
    return
   }
   Start-Sleep -Milliseconds 75
  }while($menuWatch.Elapsed.TotalSeconds -lt 2)
  Start-Sleep -Milliseconds 250
 }while($watch.Elapsed.TotalSeconds -lt 45)
 throw "Actual exact uninstall menu item unavailable for $name after $opens harmless menu opens"
}
function Uninstall-App-Through-Ui([string]$name,[string]$app){
 Search $name
 Activate-UninstallMenu $name
 [void](Wait-Named ("D"+[char]0x00e9+"sinstaller $name"))
 # Modal contains the exact app in its title; background card is legitimately hidden.
 Click-Control 'Confirmer' 'Button' '' 90 ("D"+[char]0x00e9+"sinstaller $name")
 Wait-Until { $null -eq (App-State $app) } "$app removed through actual UI confirmation" 120
 [void](Wait-EnabledNamed 'Installer Windows' 'Button' 60 $name)
 Check "actual $name UI uninstall confirmed"
}
try{
 Save-Report
 Need (-not (Test-Path $install) -and -not (Test-Path $prefDir) -and -not (Test-Path $localDir) -and -not (Test-Path $webProfile)) 'Runner is not clean; do not touch an existing installation or profile'
 Need (-not (Get-Process DreamHub -ErrorAction SilentlyContinue)) 'Unexpected running Hub'
 $r.old_setup_sha256=Sha $OldSetup
 $r.setup_sha256=Sha $NewSetup
 Need ($r.old_setup_sha256 -eq '294f2ad5c3594e12e4644dda67019eb88ead9149bd5bff192b87f8ad225370a8') 'Wrong previous official setup bytes'
 Need ($r.setup_sha256 -eq $NewSetupSHA.ToLowerInvariant()) 'Wrong candidate setup bytes'
 New-Item -ItemType Directory -Path $webProfile,$docDir|Out-Null
 [IO.File]::WriteAllText($doc,'synthetic DreamHub project witness')
 $docSha=Sha $doc
 Run-Installer $OldSetup $install
 $r.old_exe_sha256=Sha $exe
 Need ($r.old_exe_sha256 -eq 'c676584f80a63baf4a7c2a07a582e6daf60220239ef773704852085e203edc4f') 'Old installed binary differs'
 Start-Hub $true
 Wait-Until { (Handle) -ne [IntPtr]::Zero -and (Test-Path $pref) } 'old installed Hub actual window and real preferences'
 $oldPrefSha=Sha $pref
 $prefs=Get-Content -LiteralPath $pref -Raw|ConvertFrom-Json
 $script:store=[IO.Path]::GetFullPath($prefs.store)
 Need ($script:store.StartsWith([IO.Path]::GetFullPath($localDir)+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) 'Test store not in isolated clean runner app profile'
 Need (Test-Path (Join-Path $script:store '.animyou-store')) 'Managed store marker missing'
 [IO.File]::WriteAllText($prefWitness,'{"synthetic":true}')
 $prefWitnessSha=Sha $prefWitness
 Stop-Hub
 Check 'previous exact official setup installed, actual window and existing real prefs retained'
 Run-Installer $NewSetup $install
 $r.exe_sha256=Sha $exe
 Need ($r.exe_sha256 -eq $ExpectedNewExeSHA.ToLowerInvariant()) 'Candidate installed PE differs from qualified expected payload'
 Need ((Sha $pref) -eq $oldPrefSha -and (Sha $prefWitness) -eq $prefWitnessSha -and (Sha $doc) -eq $docSha) 'Upgrade changed real preferences or witness'
 $r.upgrade_exact=$true;$r.preferences_preserved=$true
 Check 'actual upgrade from V0.90 to exact V0.90.1 without resetting existing preferences'
 $script:expectedTitle='DreamHub*0.90.1*'
 Start-Hub $true
 [void](Wait-Named '23 applications' '' 60)
 Capture-Client 'offline-catalog'
 # Notice is below the grid; narrow actual search so it is physically visible.
 Search 'Bitmap';[void](Wait-Named '1 application')
 [void](Wait-Named ('V'+[char]0x00e9+'rification des paquets Windows indisponible') '' 75 $true)
 Capture-Client 'offline-bitmap'
 Search '';[void](Wait-Named '23 applications')
 $r.catalog_count=23;$r.offline_retained=$true
 Check 'actual native catalogue has 23 entries while signed network is unavailable'
 foreach($name in @('Bitmap','Vector','DreamWeb','DWCDB','Animyou Gestion')){
  Search $name;[void](Wait-Named '1 application');[void](Wait-Named $name)
  if($name -eq 'Bitmap' -or $name -eq 'Vector'){
   Need ($null -eq (Find-Named 'Installer Windows' 'Button')) 'Offline install action should be hidden (signature unavailable)'
   [void](Wait-Named 'Ouvrir PWA' 'Button')
  }
 }
 $r.offline_installer_hidden=$true
 Search '';[void](Wait-Named '23 applications')
 Search 'Bitmap'
 Click-Control 'Ajouter aux favoris : Bitmap' 'Button' 'Bitmap'
 [void](Wait-Named 'Retirer des favoris : Bitmap' 'Button')
 Search ''
 Check 'actual search, all three web additions, and offline fail-closed install actions'
 Stop-Hub
 Need ((Sha $pref) -eq $oldPrefSha) 'Offline session changed native prefs'
 Start-Hub $false
 [void](Wait-Named '23 applications' '' 60)
 Search 'Bitmap';[void](Wait-Named '1 application')
 [void](Wait-Named ('Catalogue Windows sign'+[char]0x00e9+' v'+[char]0x00e9+'rifi'+[char]0x00e9) '' 120)
 [void](Wait-Named 'Retirer des favoris : Bitmap' 'Button')
 $r.favorite_preserved=$true
 $s=State
 Need ($s -and $s.sequence -eq 1) 'Expected exact currently published signed sequence 1'
 $r.official_index_sequence=[int]$s.sequence
 Check 'real signed live sequence 1 and persisted favorite after restart'
 Install-App-Through-Ui 'Bitmap' 'bitmap' '3712eaf7b5c96b5e6e1e133a9ab28443d2c9409acd9273a6b891ead653bf2ae9' '7ca509cf01b34e4699cf32d437c6d1acea8364991afa51d36e0fa1f775ab3754'
 Install-App-Through-Ui 'Vector' 'vector' '79f3096c291213953d37c0de38c3cf5a4ddea56873b6be23c96079d396a92530' '54da17c9c74fb9daa96fe680b5242c4a419c226ba0bc3848dd1aed9b9ee18fdc'
 # No repeated engine test: exact Bitmap/Vector binaries already independently qualified.
 Uninstall-App-Through-Ui 'Bitmap' 'bitmap'
 Uninstall-App-Through-Ui 'Vector' 'vector'
 $r.managed_uninstalled_from_ui=$true
 Search '';[void](Wait-Named '23 applications')
 Capture-Client 'after-managed-uninstall'
 Stop-Hub
 Need ((Sha $pref) -eq $oldPrefSha -and (Sha $prefWitness) -eq $prefWitnessSha -and (Sha $doc) -eq $docSha) 'Managed uninstall modified user preferences or document witness'
 Need ((Sha $exe) -eq $r.exe_sha256) 'Installed Hub executable changed during actual UI qualification'
 $artifactExe=Join-Path $ReportDir 'DreamHub.exe'
 Copy-Item -LiteralPath $exe -Destination $artifactExe -Force
 $r.installed_exe_artifact_sha256=Sha $artifactExe
 Need ($r.installed_exe_artifact_sha256 -eq $r.exe_sha256) 'Archived installed executable differs'
 Save-Report
 $uninstaller=@(Get-ChildItem -LiteralPath $install -Filter 'uninstall*.exe')
 Need ($uninstaller.Count -eq 1) 'Hub uninstaller missing'
 $un=Start-Process -FilePath $uninstaller[0].FullName -ArgumentList '/S' -Wait -PassThru
 Need ($un.ExitCode -eq 0) 'Hub uninstaller exit not zero'
 Wait-Until { -not (Test-Path $exe) } 'actual Hub uninstall'
 Need ((Sha $pref) -eq $oldPrefSha -and (Sha $prefWitness) -eq $prefWitnessSha -and (Sha $doc) -eq $docSha) 'Hub uninstall modified native prefs or synthetic documents'
 $r.hub_uninstalled=$true;$r.witnesses_preserved=$true
 Check 'actual managed and Hub uninstall preserve native prefs and document witnesses'
 $r.status='passed';Save-Report
}catch{
 $r.error=$_.Exception.Message;Save-Report
 # On failure preserve only this disposable QA window's bounded accessible labels,
 # and a best-effort client capture. Never overwrite the original exception.
 try{
   $root=Root
   if($root){$nodes=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition);$labels=@()
    foreach($element in $nodes){if($labels.Count -ge 80){break};try{$cur=$element.Current;if(-not $cur.IsOffscreen -and $cur.Name){$label=[string]$cur.Name;$labels+= [ordered]@{name=$label.Substring(0,[Math]::Min(100,$label.Length));type=$cur.ControlType.ProgrammaticName;enabled=$cur.IsEnabled;offscreen=$cur.IsOffscreen}}}catch{}}
    $r.failure_accessible_controls=$labels
   }
 }catch{$r.failure_uia_error_type=$_.Exception.GetType().Name}
 try{if((Handle) -ne [IntPtr]::Zero){Capture-Client 'failure'}}catch{$r.failure_capture_error_type=$_.Exception.GetType().Name}
 Save-Report
 throw
}finally{
 if($script:hubProcess -and -not $script:hubProcess.HasExited){
  try{[void]$script:hubProcess.CloseMainWindow();if(-not $script:hubProcess.WaitForExit(10000)){$script:hubProcess.Kill()}}catch{}
 }
 Save-Report
}
