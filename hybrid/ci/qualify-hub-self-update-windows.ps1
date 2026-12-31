param(
 [Parameter(Mandatory=$true)][string]$ProdOldSetup,
 [Parameter(Mandatory=$true)][string]$ProdNewSetup,
 [Parameter(Mandatory=$true)][string]$ProdExpectedExeSHA,
 [Parameter(Mandatory=$true)][string]$QACurrentSetup,
 [Parameter(Mandatory=$true)][string]$FixtureRoot,
 [Parameter(Mandatory=$true)][string]$FixtureScript,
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
 [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(Point p);
 [DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr h,uint flags);
 [DllImport("user32.dll")] public static extern void mouse_event(uint flags,uint dx,uint dy,uint data,UIntPtr extra);
}
'@
[void][HubUiNative]::SetProcessDPIAware()
$ProdOldSetup=(Resolve-Path $ProdOldSetup).Path
$ProdNewSetup=(Resolve-Path $ProdNewSetup).Path
$QACurrentSetup=(Resolve-Path $QACurrentSetup).Path
$FixtureRoot=(Resolve-Path $FixtureRoot).Path
$FixtureScript=(Resolve-Path $FixtureScript).Path
$ReportDir=[IO.Path]::GetFullPath($ReportDir)
New-Item -ItemType Directory -Force -Path $ReportDir|Out-Null
$reportPath=Join-Path $ReportDir 'hub-self-update-qualification.json'
$r=[ordered]@{
 schema=1;status='failed_or_incomplete';actual_windows=$true;scope='exact production installer upgrade smoke plus real isolated fixture Windows self-updater; fixture key and loopback origin are not production'
 prod_exact_setup_sha256=$null;prod_exact_exe_sha256=$null;prod_old_to_new_upgrade=$false;prod_catalogue_visible=$false;prod_preferences_preserved=$false
 qa_current_setup_sha256=$null;qa_current_exe_sha256=$null;qa_future_exe_sha256=$null;qa_fixture_public_key=$null
 bad_signature_refused=$false;actual_auto_startup_opt_in=$false;target_installed_exact_before_rollback=$false;health_timeout_rollback=$false;rollback_relaunched_exact=$false;failed_version_not_auto_retried=$false;actual_manual_top_update=$false;future_relaunched_exact=$false;future_health_ack=$false;preferences_preserved=$false;favorite_preserved=$false;managed_bitmap_preserved=$false;monotone_sequence_preserved=$false
 checks=@();screenshots=@();error=$null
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
$install=Join-Path $env:RUNNER_TEMP 'AY-DreamHub-V0902-Prod'
$webProfile=Join-Path $env:RUNNER_TEMP 'AY-DreamHub-V0902-Prod-WebView2'
$prefDir=Join-Path $env:APPDATA 'com.animyou.dreamhub'
$localDir=Join-Path $env:LOCALAPPDATA 'com.animyou.dreamhub'
$pref=Join-Path $prefDir 'native-prefs.json'
$exe=Join-Path $install 'DreamHub.exe'
$docDir=Join-Path $env:RUNNER_TEMP 'AY-DreamHub-V0902-SyntheticProjects'
$doc=Join-Path $docDir 'preserve.project'
$prefWitness=Join-Path $prefDir 'qualification-preserve.json'
$script:hubProcess=$null
$script:expectedTitle='DreamHub*0.90.1*'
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
 }else{$psi.EnvironmentVariables['NO_PROXY']='127.0.0.1,localhost'}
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
 # During WebView/NSIS startup the process can exist before a usable titled
 # visible and responsive HWND. These are transient waits, not a bug verdict.
 if($h -eq [IntPtr]::Zero -or $p.MainWindowTitle -notlike $script:expectedTitle -or -not $p.Path){return [IntPtr]::Zero}
 Need (([IO.Path]::GetFullPath($p.Path)).Equals([IO.Path]::GetFullPath($exe),[StringComparison]::OrdinalIgnoreCase)) 'Wrong native host executable path'
 if(-not [HubUiNative]::IsWindow($h) -or -not [HubUiNative]::IsWindowVisible($h) -or -not $p.Responding){return [IntPtr]::Zero}
 [uint32]$owner=0
 [void][HubUiNative]::GetWindowThreadProcessId($h,[ref]$owner)
 if($owner -eq 0){return [IntPtr]::Zero}
 Need ($owner -eq $p.Id) 'Actual HWND owner mismatch'
 return $h
}
function Wait-ActualWindow([int]$seconds=90){
 $deadline=[DateTime]::UtcNow.AddSeconds($seconds)
 do{
  $h=Handle
  if($h -ne [IntPtr]::Zero){return $h}
  Start-Sleep -Milliseconds 250
 }while([DateTime]::UtcNow -lt $deadline)
 throw 'Actual native Hub never exposed a visible responsive matching HWND within bounded startup wait'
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
 $h=Wait-ActualWindow 90
 $deadline=[DateTime]::UtcNow.AddSeconds(8)
 do{
  $current=Handle
  if($current -eq [IntPtr]::Zero){Start-Sleep -Milliseconds 250;continue}
  $h=$current # same validated PID/path/title; no click from a stale handle
  if([HubUiNative]::GetForegroundWindow() -eq $h){return $h}
  [void][HubUiNative]::ShowWindow($h,5)
  [void][HubUiNative]::SetForegroundWindow($h)
  if([HubUiNative]::GetForegroundWindow() -ne $h){
   $shell=New-Object -ComObject WScript.Shell;[void]$shell.AppActivate($script:hubProcess.Id)
  }
  Start-Sleep -Milliseconds 250
 }while([DateTime]::UtcNow -lt $deadline)
 Need ([HubUiNative]::GetForegroundWindow() -eq $h -and (Handle) -eq $h) 'Cannot safely focus the isolated native Hub window after bounded activation'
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
function Click-PhysicalControl([string]$name,[string]$type='',[string]$card='',[int]$seconds=90,[string]$dialog=''){
 $h=Front
 $element=Wait-EnabledNamed $name $type $seconds $card $dialog
 Invoke-VerifiedElement $element $h $true
}
function Invoke-VerifiedElement([System.Windows.Automation.AutomationElement]$element,[IntPtr]$h,[bool]$physical=$false){
 Need ($element.Current.IsEnabled -and -not $element.Current.IsOffscreen) 'Actual UI control became disabled or not visible before action'
 Need ([HubUiNative]::GetForegroundWindow() -eq $h -and (Handle) -eq $h) 'Actual Hub lost focus before action'
 $p=$null
 if(-not $physical -and $element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$p)){
  ([System.Windows.Automation.InvokePattern]$p).Invoke();return
 }
 # Physical click only on a visible accessible control inside verified foreground client.
 $b=$element.Current.BoundingRectangle
 $point=New-Object HubUiNative+Point;$rect=New-Object HubUiNative+Rect
 Need ([HubUiNative]::GetClientRect($h,[ref]$rect) -and [HubUiNative]::ClientToScreen($h,[ref]$point)) 'Cannot determine actual client rectangle'
 $x=[int]($b.Left+$b.Width/2);$y=[int]($b.Top+$b.Height/2)
 Need ($x -ge $point.X -and $x -lt ($point.X+$rect.Right) -and $y -ge $point.Y -and $y -lt ($point.Y+$rect.Bottom) -and [HubUiNative]::GetForegroundWindow() -eq $h) 'Refusing click outside actual native Hub client'
 $hit=New-Object HubUiNative+Point;$hit.X=$x;$hit.Y=$y
 $under=[HubUiNative]::WindowFromPoint($hit)
 Need ($under -ne [IntPtr]::Zero -and [HubUiNative]::GetAncestor($under,2) -eq $h -and (Handle) -eq $h) 'Refusing physical input when exact Hub is not under pointer'
 # Recheck the live element bounds after pointer movement; no retries of actions.
 Need ([HubUiNative]::SetCursorPos($x,$y)) 'Cannot move pointer to exact accessible control'
 $fresh=$element.Current
 $box=$fresh.BoundingRectangle
 Need ($fresh.IsEnabled -and -not $fresh.IsOffscreen -and $box.Contains([System.Windows.Point]::new($x,$y)) -and [HubUiNative]::GetForegroundWindow() -eq $h -and [HubUiNative]::GetAncestor([HubUiNative]::WindowFromPoint($hit),2) -eq $h) 'Refusing physical click on stale/covered control'
 [HubUiNative]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
 [HubUiNative]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
 # A confirm may legitimately close the host immediately. Never issue more input.
 if(-not $script:hubProcess.HasExited){$after=Handle;if($after -ne [IntPtr]::Zero){Need ($after -eq $h) 'Unexpected native HWND change after single physical click'}}

}
function Search([string]$query){
 # Vector also matches AniToon description; the preserved VectorLab alias is unique.
 if($query -eq 'Vector'){$query='VectorLab'}
 [void](Wait-ActualWindow 90)
 [void](Wait-Named 'Rechercher une application' 'Edit' 60)
 $h=Front;$field=Wait-EnabledNamed 'Rechercher une application' 'Edit';$field.SetFocus()
 Need ([HubUiNative]::GetForegroundWindow() -eq $h -and (Handle) -eq $h) 'Refusing search keyboard input outside exact native Hub'
 [System.Windows.Forms.SendKeys]::SendWait('^a{BACKSPACE}')
 if($query){Need ([HubUiNative]::GetForegroundWindow() -eq $h -and (Handle) -eq $h) 'Native Hub lost focus during search';[System.Windows.Forms.SendKeys]::SendWait($query)}
 Start-Sleep -Milliseconds 150
}
function Capture-Client([string]$name){
 $h=Wait-ActualWindow 30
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
function State {try{return (Get-Content -LiteralPath (Join-Path $script:store 'state.json') -Raw|ConvertFrom-Json)}catch{return $null}}
function Switch-Mode([string]$mode){Need (@('bad-signature','rollback','success') -contains $mode) 'Unknown test fixture mode';[IO.File]::WriteAllText((Join-Path $FixtureRoot 'active.txt'),$mode)}
function Select-RelaunchedHub([string]$version,[string]$peSHA){
 $script:expectedTitle="DreamHub*$version*"
 Wait-Until {
  $procs=@(Get-Process DreamHub -ErrorAction SilentlyContinue|Where-Object {try{([IO.Path]::GetFullPath($_.Path)).Equals([IO.Path]::GetFullPath($exe),[StringComparison]::OrdinalIgnoreCase)}catch{$false}})
  if($procs.Count -ne 1 -or $procs[0].MainWindowTitle -notlike $script:expectedTitle){return $false}
  if($procs[0].HasExited){return $false}
  $script:hubProcess=$procs[0]
  try{return ((Handle) -ne [IntPtr]::Zero)}catch{if($script:hubProcess.HasExited){return $false};throw}
 } "unique actual relaunched Hub $version" 150
 [void](Wait-ActualWindow 90)
 Need ((Sha $exe) -eq $peSHA) 'Relaunched installed binary differs'
 [void](Wait-Named '23 applications' '' 90)
}
function Actual-Hub-Uninstall{
 $uninstaller=@(Get-ChildItem -LiteralPath $install -Filter 'uninstall*.exe')
 Need ($uninstaller.Count -eq 1) 'Hub uninstaller missing'
 $un=Start-Process -FilePath $uninstaller[0].FullName -ArgumentList '/S' -Wait -PassThru
 Need ($un.ExitCode -eq 0) 'Hub uninstall failed'
 Wait-Until { -not (Test-Path $exe) } 'Hub uninstall removed exact binary'
}
$server=$null
$sentinel=Join-Path $env:RUNNER_TEMP 'AY-DH-QA-SUPPRESS-ACK'
try{
 Save-Report
 Need (-not (Test-Path $install) -and -not (Test-Path $prefDir) -and -not (Test-Path $localDir) -and -not (Test-Path $webProfile) -and -not (Test-Path $sentinel)) 'Not clean disposable runner'
 Need (-not (Get-Process DreamHub -ErrorAction SilentlyContinue)) 'Unexpected actual running Hub'
 Need ((Sha $ProdOldSetup) -eq 'cae34ac10456812e0749b83a06fd186e219c9dca78c5048545c8668a783d6bc8') 'Wrong official V0.90.1 setup'
 New-Item -ItemType Directory -Path $webProfile,$docDir|Out-Null
 [IO.File]::WriteAllText($doc,'synthetic production project witness');$docSha=Sha $doc
 Run-Installer $ProdOldSetup $install
 Need ((Sha $exe) -eq 'bc9f723aa9a552d8e87528f995fed3160133eda2693e01ee69dd0f0c8dfcd207') 'Wrong official previous installed PE'
 Start-Hub $true
 Wait-Until { (Handle) -ne [IntPtr]::Zero -and (Test-Path $pref) } 'official previous old Hub actual window and prefs'
 $prefSha=Sha $pref
 [IO.File]::WriteAllText($prefWitness,'{"synthetic":true}');$prefWitnessSHA=Sha $prefWitness
 Stop-Hub
 $r.prod_exact_setup_sha256=Sha $ProdNewSetup
 Run-Installer $ProdNewSetup $install
 $r.prod_exact_exe_sha256=Sha $exe
 Need ($r.prod_exact_exe_sha256 -eq $ProdExpectedExeSHA.ToLowerInvariant()) 'Production NSIS candidate installed PE differs'
 Need ((Sha $pref) -eq $prefSha -and (Sha $prefWitness) -eq $prefWitnessSHA -and (Sha $doc) -eq $docSha) 'Production upgrade changed prefs or project'
 $r.prod_old_to_new_upgrade=$true;$r.prod_preferences_preserved=$true
 $script:expectedTitle='DreamHub*0.90.2*';Start-Hub $true
 [void](Wait-ActualWindow 90);[void](Wait-Named '23 applications' '' 90)
 Capture-Client 'production-v0902-exact'
 $r.prod_catalogue_visible=$true
 Copy-Item -LiteralPath $exe -Destination (Join-Path $ReportDir 'DreamHub.exe')
 Need ((Sha (Join-Path $ReportDir 'DreamHub.exe')) -eq $r.prod_exact_exe_sha256) 'Archived actual production PE differs'
 Stop-Hub;Actual-Hub-Uninstall
 Need ((Sha $pref) -eq $prefSha -and (Sha $prefWitness) -eq $prefWitnessSHA -and (Sha $doc) -eq $docSha) 'Production NSIS uninstall modified witnesses'
 Check 'actual exact official .1 -> .2 NSIS upgrade, real catalogue, prefs/project and uninstall preserved; not a claim old .1 self-updated'
 # Park only synthetic profiles created on this clean runner. Preserve them.
 $parkPref=$prefDir+'-prod-qa-proof';$parkLocal=$localDir+'-prod-qa-proof'
 Need (-not (Test-Path $parkPref) -and -not (Test-Path $parkLocal)) 'QA profile parking collision'
 Move-Item -LiteralPath $prefDir -Destination $parkPref
 Move-Item -LiteralPath $localDir -Destination $parkLocal
 $install=Join-Path $env:RUNNER_TEMP 'AY-DreamHub-V0902-QA'
 $webProfile=Join-Path $env:RUNNER_TEMP 'AY-DreamHub-V0902-QA-WebView2'
 $exe=Join-Path $install 'DreamHub.exe'
 New-Item -ItemType Directory -Path $webProfile|Out-Null
 $fixture=Get-Content -LiteralPath (Join-Path $FixtureRoot 'fixture-proof.json') -Raw|ConvertFrom-Json
 $r.qa_fixture_public_key=$fixture.qa_public_key
 Need ($r.qa_fixture_public_key -match '^[a-f0-9]{64}$' -and $r.qa_fixture_public_key -ne 'dc4a94b1b87c60a519190247e4bb638eae338aed2b76192f3a6a0a3cdc1902a4') 'Production key forbidden in QA'
 $cur=$fixture.qa_setup_and_pe.PSObject.Properties['0.90.2'].Value;$future=$fixture.qa_setup_and_pe.PSObject.Properties['0.90.3'].Value
 $r.qa_current_setup_sha256=Sha $QACurrentSetup
 Need ($r.qa_current_setup_sha256 -eq $cur.setup_sha256 -and $r.qa_current_setup_sha256 -ne $r.prod_exact_setup_sha256) 'QA installer identity mismatch'
 $r.qa_current_exe_sha256=$cur.exe_sha256;$r.qa_future_exe_sha256=$future.exe_sha256
 Need ($r.qa_current_exe_sha256 -ne $r.prod_exact_exe_sha256 -and $r.qa_future_exe_sha256 -ne $r.qa_current_exe_sha256) 'Fixture identity mismatch'
 Copy-Item -LiteralPath (Join-Path $FixtureRoot 'fixture-proof.json') -Destination (Join-Path $ReportDir 'fixture-proof.json')
 $python=(Get-Command python -ErrorAction Stop).Source
 $server=Start-Process -FilePath $python -ArgumentList @("`"$FixtureScript`"",'serve','--root',"`"$FixtureRoot`"") -PassThru -WindowStyle Hidden
 Wait-Until {try{(Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:47892/distribution/index.json' -TimeoutSec 2).StatusCode -eq 200}catch{$false}} 'isolated signed fixture loopback server' 25
 Switch-Mode 'bad-signature';Run-Installer $QACurrentSetup $install
 Need ((Sha $exe) -eq $cur.exe_sha256) 'QA installed initial PE differs'
 Start-Hub $false
 [void](Wait-ActualWindow 90);[void](Wait-Named '23 applications' '' 90)
 [void](Wait-Named ('Mise '+[char]0x00e0+' jour de DreamHub indisponible') '' 90 $true)
 Need ($null -eq (Find-Named ('Mettre '+[char]0x00e0+' jour '+[char]0x00b7+' V0.90.3') 'Button')) 'Tampered sidecar exposed a top update action'
 $r.bad_signature_refused=$true
 Capture-Client 'qa-bad-sidecar-refused'
 Wait-Until { Test-Path $pref } 'actual native QA prefs'
 $prefs=Get-Content -LiteralPath $pref -Raw|ConvertFrom-Json
 $script:store=[IO.Path]::GetFullPath($prefs.store)
 Need ($script:store.StartsWith([IO.Path]::GetFullPath($localDir)+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) 'Wrong QA managed store'
 $qaPrefSHA=Sha $pref
 [IO.File]::WriteAllText($prefWitness,'{"qa":true}');$qaPrefWitnessSHA=Sha $prefWitness
 Stop-Hub
 & python $FixtureScript seed --root $FixtureRoot --store $script:store
 Need ($LASTEXITCODE -eq 0) 'Authentic Bitmap fixture restoration failed'
 $bitmap=(State).active.bitmap
 $bitmapDir=Join-Path (Join-Path (Join-Path $script:store 'versions') 'bitmap') ('0.0.3-'+$bitmap.package_sha256.Substring(0,16))
 $bitmapExe=Join-Path $bitmapDir 'Bitmap.exe'
 $receipt=Join-Path (Join-Path $script:store 'receipts') ($bitmap.package_sha256+'.json')
 $bitmapSHA=Sha $bitmapExe;$receiptSHA=Sha $receipt
 Need ($bitmapSHA -eq '3712eaf7b5c96b5e6e1e133a9ab28443d2c9409acd9273a6b891ead653bf2ae9') 'Wrong actual Bitmap witness PE'
 Start-Hub $false
 [void](Wait-ActualWindow 90);[void](Wait-Named '23 applications' '' 90)
 Search 'Bitmap';[void](Wait-Named '1 application');[void](Wait-EnabledNamed 'Ouvrir Windows' 'Button' 90 'Bitmap')
 Click-Control 'Ajouter aux favoris : Bitmap' 'Button' 'Bitmap'
 [void](Wait-Named 'Retirer des favoris : Bitmap' 'Button')
 Search ''
 # Actual option, separate file; existing native-prefs schema must not change.
 Click-Control ('Param'+[char]0x00e8+'tres') 'Button'
 $option=Wait-EnabledNamed ('Mettre '+[char]0x00e0+' jour DreamHub automatiquement au d'+[char]0x00e9+'marrage') 'CheckBox' 30
 $toggle=$null;Need ($option.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$toggle)) 'Actual self-update opt-in TogglePattern absent'
 Need (([System.Windows.Automation.TogglePattern]$toggle).Current.ToggleState -eq [System.Windows.Automation.ToggleState]::Off) 'Self-update must be opt-in'
 ([System.Windows.Automation.TogglePattern]$toggle).Toggle()
 $optionName=('Mettre '+[char]0x00e0+' jour DreamHub automatiquement au d'+[char]0x00e9+'marrage')
 Wait-Until {$newOption=Find-Named $optionName 'CheckBox';$tp=$null;($null -ne $newOption) -and $newOption.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$tp) -and (([System.Windows.Automation.TogglePattern]$tp).Current.ToggleState -eq [System.Windows.Automation.ToggleState]::On)} 'actual opt-in checked in WebView2' 12
 $autoPath=Join-Path $prefDir 'hub-auto-update.json'
 $settingsTitle=('Param'+[char]0x00e8+'tres Windows')
 $r.opt_in_diagnostics=[ordered]@{check_state_on=$true;file_existed_before=(Test-Path -LiteralPath $autoPath);save_click='single_physical_verified_hwnd';dialog_closed=$false;file_exists_after=$false;file_valid_enabled=$false}
 Need (-not $r.opt_in_diagnostics.file_existed_before) 'Unexpected pre-existing auto opt-in file'
 Click-PhysicalControl 'Enregistrer' 'Button' '' 45 $settingsTitle
 try{
  Wait-Until {
   $r.opt_in_diagnostics.dialog_closed=($null -eq (Find-Named $settingsTitle 'Text'))
   $r.opt_in_diagnostics.file_exists_after=(Test-Path -LiteralPath $autoPath)
   if($r.opt_in_diagnostics.file_exists_after){try{$value=Get-Content -LiteralPath $autoPath -Raw|ConvertFrom-Json;$r.opt_in_diagnostics.file_valid_enabled=($value.enabled -is [bool] -and $value.enabled -and @($value.PSObject.Properties).Count -eq 1)}catch{$r.opt_in_diagnostics.file_valid_enabled=$false}}
   return ($r.opt_in_diagnostics.dialog_closed -and $r.opt_in_diagnostics.file_valid_enabled)
  } 'actual physical save closed settings and separate opt-in persisted' 45
 }catch{
  $original=$_
  # Preserve failed modal screenshot first, then cancel without modifying settings.
  try{
   Capture-Client 'failure-opt-in-settings'
   if(-not $r.opt_in_diagnostics.dialog_closed){
    $h=Front;Need ([HubUiNative]::GetForegroundWindow() -eq $h -and (Handle) -eq $h) 'Refuse diagnostic keystroke outside exact Hub'
    [System.Windows.Forms.SendKeys]::SendWait('{ESC}')
    Start-Sleep -Milliseconds 500
   }
   $messages=@();$root=Root
   if($root){foreach($n in $root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)){if($messages.Count -ge 35){break};try{$c=$n.Current;if($c.ControlType.ProgrammaticName -eq 'ControlType.Text' -and $c.Name -and ($c.Name -match '(Windows|indisponible|invalide|Erreur|permission|denied|configuration|dossier|li.e|operation|Op.ration)')){$msg=[string]$c.Name;$messages+=$msg.Substring(0,[Math]::Min(250,$msg.Length))}}catch{}}}
   $r.opt_in_diagnostics.notice_candidates=$messages
   Capture-Client 'failure-opt-in-notice'
  }catch{$r.opt_in_diagnostics.read_only_diagnostic_error_type=$_.Exception.GetType().Name}
  Save-Report
  throw $original
 }
 Need ((Sha $pref) -eq $qaPrefSHA) 'Opt-in overwrote original native prefs schema'
 $autoSHA=Sha $autoPath
 Stop-Hub
 Check 'bad integrity signature refused, actual signed Bitmap healthy, favorite and explicit separate auto opt-in persisted'
 # Exact signed future installer; deliberately suppress only QA .3 startup ACK.
 [IO.File]::WriteAllText($sentinel,'QA only health failure')
 Switch-Mode 'rollback';Start-Hub $false
 $last=Join-Path (Join-Path $localDir 'hub-update-cache') 'last-result.json'
 Wait-Until {try{($v=Get-Content -LiteralPath $last -Raw|ConvertFrom-Json).status -eq 'rolled_back' -and $v.target -eq '0.90.3'}catch{$false}} 'actual automatic startup update followed by verified rollback' 240
 $rollback=Get-Content -LiteralPath $last -Raw|ConvertFrom-Json
 Need ($rollback.target_installed_exact -eq $true -and $rollback.failure_stage -eq 'startup_health' -and $rollback.running -eq '0.90.2') 'Rollback did not follow real exact target install and missing startup health'
 $r.actual_auto_startup_opt_in=$true;$r.target_installed_exact_before_rollback=$true;$r.health_timeout_rollback=$true
 Select-RelaunchedHub '0.90.2' $cur.exe_sha256
 $r.rollback_relaunched_exact=$true
 Need ((State).sequence -eq 101) 'Rollback lowered signed sequence'
 $rollbackProof=Join-Path $ReportDir 'qa-rollback-result.json';Copy-Item -LiteralPath $last -Destination $rollbackProof
 Capture-Client 'qa-rollback-relaunched'
 Search 'Bitmap';[void](Wait-Named 'Retirer des favoris : Bitmap' 'Button');[void](Wait-EnabledNamed 'Ouvrir Windows' 'Button' 90 'Bitmap')
 Need ((Sha $bitmapExe) -eq $bitmapSHA -and (Sha $receipt) -eq $receiptSHA -and (Sha $pref) -eq $qaPrefSHA -and (Sha $prefWitness) -eq $qaPrefWitnessSHA -and (Sha $autoPath) -eq $autoSHA -and (Sha $doc) -eq $docSha) 'Rollback altered managed app/preferences/documents'
 $rollbackResultSHA=Sha $last
 Search '';Stop-Hub;Start-Hub $false
 [void](Wait-ActualWindow 90);[void](Wait-Named '23 applications' '' 90)
 [void](Wait-EnabledNamed ('Mettre '+[char]0x00e0+' jour '+[char]0x00b7+' V0.90.3') 'Button' 90)
 Start-Sleep -Seconds 5
 Need (-not $script:hubProcess.HasExited -and (Sha $exe) -eq $cur.exe_sha256 -and (Sha $last) -eq $rollbackResultSHA -and (State).sequence -eq 101) 'Failed identical version automatically retried'
 $r.failed_version_not_auto_retried=$true
 Check 'real opt-in auto startup, exact future PE installed, missing QA ACK caused actual rollback/relaunch; no repeated auto attempt; witnesses preserved'
 # Remove only the synthetic ACK failure sentinel and advance the signed sequence.
 Stop-Hub;Remove-Item -LiteralPath $sentinel -Force;Switch-Mode 'success';Start-Hub $false
 [void](Wait-ActualWindow 90);[void](Wait-Named '23 applications' '' 90)
 $label='Mettre '+[char]0x00e0+' jour '+[char]0x00b7+' V0.90.3'
 [void](Wait-EnabledNamed $label 'Button' 90)
 Capture-Client 'qa-manual-top-update'
 Click-PhysicalControl $label 'Button'
 $dialog=('Mettre '+[char]0x00e0+' jour vers V0.90.3 de DreamHub')
 [void](Wait-Named $dialog)
 Capture-Client 'qa-manual-confirm'
 Click-PhysicalControl 'Confirmer' 'Button' '' 60 $dialog
 $r.actual_manual_top_update=$true
 Wait-Until {try{($v=Get-Content -LiteralPath $last -Raw|ConvertFrom-Json).status -eq 'installed' -and $v.target -eq '0.90.3'}catch{$false}} 'actual manual signed self-update completion' 240
 $success=Get-Content -LiteralPath $last -Raw|ConvertFrom-Json
 Need ($success.running -eq '0.90.3' -and $success.target_installed_exact -eq $true -and $null -eq $success.failure_stage) 'Actual update lacked successful verified target'
 Select-RelaunchedHub '0.90.3' $future.exe_sha256
 $r.future_relaunched_exact=$true
 $jobs=@(Get-ChildItem -LiteralPath (Join-Path $localDir 'hub-update-cache') -Directory -Filter 'job-*'|Where-Object {Test-Path (Join-Path $_.FullName 'health-target.json')})
 Need ($jobs.Count -ge 1) 'No actual health acknowledgment file'
 $matching=@($jobs|Where-Object {try{$ack=Get-Content -LiteralPath (Join-Path $_.FullName 'health-target.json') -Raw|ConvertFrom-Json;$ack.pid -eq $script:hubProcess.Id -and $ack.version -eq '0.90.3'}catch{$false}})
 Need ($matching.Count -eq 1) 'Actual relaunched process health ACK identity mismatch'
 $r.future_health_ack=$true
 Need ((State).sequence -eq 102) 'Sequence did not remain monotonic'
 $r.monotone_sequence_preserved=$true
 Copy-Item -LiteralPath $last -Destination (Join-Path $ReportDir 'qa-success-result.json')
 Copy-Item -LiteralPath (Join-Path $matching[0].FullName 'health-target.json') -Destination (Join-Path $ReportDir 'qa-health-target.json')
 Capture-Client 'qa-future-relaunched'
 Search 'Bitmap';[void](Wait-Named 'Retirer des favoris : Bitmap' 'Button');[void](Wait-EnabledNamed 'Ouvrir Windows' 'Button' 90 'Bitmap')
 $r.favorite_preserved=$true
 Need ((Sha $bitmapExe) -eq $bitmapSHA -and (Sha $receipt) -eq $receiptSHA -and (State).active.bitmap.package_sha256 -eq $bitmap.package_sha256) 'Managed exact signed Bitmap changed after update'
 $r.managed_bitmap_preserved=$true
 Need ((Sha $pref) -eq $qaPrefSHA -and (Sha $prefWitness) -eq $qaPrefWitnessSHA -and (Sha $autoPath) -eq $autoSHA -and (Sha $doc) -eq $docSha) 'Update altered existing preferences/project'
 $r.preferences_preserved=$true
 Capture-Client 'qa-managed-bitmap-preserved'
 Check 'actual manual top update, verified passive NSIS, exact future PE and actual readiness ACK, Bitmap/preferences/favorite/project preserved, sequence 102'
 $r.status='passed';Save-Report
}catch{
 $r.error=$_.Exception.Message;Save-Report
 try{if($script:hubProcess){$diag=Get-Process -Id $script:hubProcess.Id -ErrorAction SilentlyContinue;$r.failure_process=[ordered]@{pid=$script:hubProcess.Id;has_exited=$script:hubProcess.HasExited;window_handle_present=($null -ne $diag -and $diag.MainWindowHandle -ne [IntPtr]::Zero);title_matches=($null -ne $diag -and $diag.MainWindowTitle -like $script:expectedTitle);responding=($null -ne $diag -and $diag.Responding)}}}catch{}
 try{
  if($script:hubProcess -and -not $script:hubProcess.HasExited){
   $root=Root;if($root){$labels=@();foreach($element in $root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)){if($labels.Count -ge 80){break};try{$cur=$element.Current;if(-not $cur.IsOffscreen -and $cur.Name){$label=[string]$cur.Name;$labels+= [ordered]@{name=$label.Substring(0,[Math]::Min(100,$label.Length));type=$cur.ControlType.ProgrammaticName;enabled=$cur.IsEnabled}}}catch{}};$r.failure_accessible_controls=$labels}
   if((Handle) -ne [IntPtr]::Zero){Capture-Client 'failure'}
  }
 }catch{$r.failure_capture_error_type=$_.Exception.GetType().Name}
 Save-Report;throw
}finally{
 if($script:hubProcess -and -not $script:hubProcess.HasExited){try{[void]$script:hubProcess.CloseMainWindow();if(-not $script:hubProcess.WaitForExit(10000)){$script:hubProcess.Kill()}}catch{}}
 if($server -and -not $server.HasExited){try{$server.Kill()}catch{}}
 if(Test-Path $sentinel){Remove-Item -LiteralPath $sentinel -Force}
 Save-Report
}
