# Scripted check of the executive report in Power BI Desktop.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File "<project folder>\src\verify_executive_report.ps1"
#
# Run "python src/check_executive_report.py" first: it writes the expected values used here.
# No mouse or keyboard input is sent. Windows are moved off-screen; if Power BI takes the focus
# while starting, it is minimised so the focus goes back. Only processes started here are closed.
#
# Launch 1: open the project, refresh, check every value, capture each page, save the .pbix.
# Launch 2: reopen that .pbix, check the values again, try both controls and every customer
#           grouping, put the starting values back and leave it open on screen.
# The .pbix and page images replace the project copies only if launch 1 passes.
#
# -Stage runs one part at a time and leaves Power BI running between parts:
#   Open (launch 1), Pages (take the page images again), Save, Reopen, Controls, Show (put the window on screen), Close.
param([ValidateSet('All', 'Open', 'Pages', 'Save', 'Reopen', 'Controls', 'Show', 'Close')][string]$Stage = 'All',
      [int]$MinFreeMB = 700, [string]$Work = (Join-Path $env:TEMP 'executive_check'))
$ErrorActionPreference = 'Stop'

$root = Split-Path $PSScriptRoot -Parent
$project = "$root\powerbi\report_executive\email_campaign_executive.pbip"
$target = "$root\powerbi\email_campaign_executive.pbix"
$figures = "$root\reports\figures"
$exe = 'C:\Program Files\Microsoft Power BI Desktop\bin\PBIDesktop.exe'
$pages = 'Summary', 'Profitability', 'Customer groups', 'Method', 'Statistics'
$expected = Get-Content "$root\powerbi\executive_expected_values.json" -Raw -Encoding UTF8 | ConvertFrom-Json
New-Item -ItemType Directory -Force -Path $Work | Out-Null
$state = Join-Path $Work 'process.txt'

$script:problems = @()
$script:appId = 0
function Say($text) { $line = "$(Get-Date -Format 'HH:mm:ss') $text"; $line; Add-Content "$Work\log.txt" $line }
function Fail($text) { $script:problems += $text; Say "PROBLEM: $text" | Out-Host }

Add-Type -AssemblyName System.Drawing, UIAutomationClient, UIAutomationTypes, System.Windows.Forms
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System; using System.Text; using System.Collections.Generic; using System.Drawing; using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public class N {
 public delegate bool P(IntPtr h, IntPtr l);
 [StructLayout(LayoutKind.Sequential)] public struct R { public int L,T,Rt,B; }
 [StructLayout(LayoutKind.Sequential)] public struct CBI { public int size; public R item; public R button; public int state; public IntPtr combo; public IntPtr edit; public IntPtr list; }
 [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] public struct SI { public int cb; public string r1, desk, title; public int x,y,cx,cy,xc,yc,fill,flags; public short show, r2; public IntPtr r3, i, o, e; }
 [StructLayout(LayoutKind.Sequential)] public struct PI { public IntPtr hp, ht; public uint pid, tid; }
 [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern bool CreateProcess(string app, StringBuilder cmd, IntPtr pa, IntPtr ta, bool inh, uint fl, IntPtr env, string dir, ref SI si, out PI pi);
 // STARTF_USESHOWWINDOW with SW_SHOWNOACTIVATE
 public static uint Start(string app, string arg){ var si=new SI(); si.cb=Marshal.SizeOf(typeof(SI)); si.flags=1; si.show=4; PI pi;
   if(!CreateProcess(app,new StringBuilder("\""+app+"\" \""+arg+"\""),IntPtr.Zero,IntPtr.Zero,false,0,IntPtr.Zero,null,ref si,out pi)) throw new Exception("CreateProcess failed"); return pi.pid; }
 [DllImport("user32.dll")] static extern bool EnumWindows(P p, IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr h, P p, IntPtr l);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
 [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a,int x,int y,int cx,int cy,uint f);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr h);
 [DllImport("user32.dll", CharSet=CharSet.Unicode, EntryPoint="SendMessageW")] public static extern IntPtr Msg(IntPtr h, int m, IntPtr w, StringBuilder l);
 [DllImport("user32.dll", CharSet=CharSet.Unicode, EntryPoint="SendMessageW")] public static extern IntPtr SetText(IntPtr h, int m, IntPtr w, string l);
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, int m, IntPtr w, IntPtr l);
 [DllImport("user32.dll")] public static extern bool GetComboBoxInfo(IntPtr h, ref CBI i);
 public static List<IntPtr> Of(uint pid){ var l=new List<IntPtr>(); EnumWindows((h,x)=>{uint p; GetWindowThreadProcessId(h,out p); if(p==pid && IsWindowVisible(h)) l.Add(h); return true;},IntPtr.Zero); return l; }
 public static List<IntPtr> Kids(IntPtr h){ var l=new List<IntPtr>(); EnumChildWindows(h,(c,x)=>{l.Add(c); return true;},IntPtr.Zero); return l; }
 public static IntPtr ListOf(IntPtr h){ var i=new CBI(); i.size=Marshal.SizeOf(typeof(CBI)); GetComboBoxInfo(h,ref i); return i.list; }
 // The report canvas starts at the first long navy run (the page header) and is 16:9.
 public static Rectangle Canvas(Bitmap b){
   var d=b.LockBits(new Rectangle(0,0,b.Width,b.Height),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
   var px=new byte[d.Stride*b.Height]; Marshal.Copy(d.Scan0,px,0,px.Length); b.UnlockBits(d);
   for(int y=0;y<b.Height;y++){ int run=0;
     for(int x=0;x<=b.Width;x++){ bool navy=false;
       if(x<b.Width){ int i=y*d.Stride+4*x; navy=Math.Abs(px[i+2]-11)<20 && Math.Abs(px[i+1]-37)<20 && Math.Abs(px[i]-69)<20; }
       if(navy){ run++; continue; }
       if(run>b.Width/2){ int h=Math.Min(run*9/16,b.Height-y); return new Rectangle(x-run,y,run,h); }
       run=0; } }
   return Rectangle.Empty; }
}
'@
[void][N]::SetProcessDPIAware()
$A = [System.Windows.Automation.AutomationElement]
$Sub = [System.Windows.Automation.TreeScope]::Descendants
$Type = [System.Windows.Automation.ControlType]

# ---------------------------------------------------------------- window handling
function Hide {
    $front = [N]::GetForegroundWindow(); $owner = 0; [void][N]::GetWindowThreadProcessId($front, [ref]$owner)
    if ($owner -eq $script:appId -and $script:grabs -lt 2) {
        $script:grabs++; [void][N]::ShowWindow($front, 6); Start-Sleep -Milliseconds 80; [void][N]::ShowWindow($front, 4)
    }
    foreach ($h in [N]::Of($script:appId)) {
        if ([N]::IsIconic($h)) { continue }
        $r = New-Object N+R; [void][N]::GetWindowRect($h, [ref]$r)
        if ($r.L -gt -5000) { [void][N]::SetWindowPos($h, [IntPtr]1, -6000, 0, 0, 0, 0x11) }
    }
}
function Pause($seconds) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) { Hide; Start-Sleep -Milliseconds 100 }
}
function Find($name, $kind) {
    $cond = New-Object System.Windows.Automation.AndCondition(
        (New-Object System.Windows.Automation.PropertyCondition($A::NameProperty, $name)),
        (New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, $kind)))
    foreach ($h in [N]::Of($script:appId)) { $e = $A::FromHandle($h).FindFirst($Sub, $cond); if ($e) { return $e } }
}
function Invoke-Named($name, $kind, $seconds) {
    $e = Find $name $kind
    if (-not $e) { return $false }
    $p = $null
    if ($e.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$p)) { $p.Select() }
    else { $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }
    Pause $seconds
    return $true
}
function Show-Page($name) { if (-not (Invoke-Named $name $Type::TabItem 9)) { Fail "page tab '$name' not found" } }

function Capture($file) {
    $best = $null
    foreach ($h in [N]::Of($script:appId)) {
        $r = New-Object N+R; [void][N]::GetWindowRect($h, [ref]$r); $area = ($r.Rt - $r.L) * ($r.B - $r.T)
        if (-not $best -or $area -gt $best.area) { $best = @{ h = $h; area = $area; w = $r.Rt - $r.L; t = $r.B - $r.T } }
    }
    # a tall, not quite full-width window leaves a margin under the page, clear of the tab tooltips
    if ([N]::IsZoomed($best.h) -or $best.w -ne 2400 -or $best.t -ne 1620) {
        [void][N]::ShowWindow($best.h, 4)
        [void][N]::SetWindowPos($best.h, [IntPtr]1, -6000, 0, 2400, 1620, 0x10)
        Pause 5
        $r = New-Object N+R; [void][N]::GetWindowRect($best.h, [ref]$r); $best.w = $r.Rt - $r.L; $best.t = $r.B - $r.T
    }
    # Power BI's web view remembers where the pointer was and draws hover buttons and tooltips there.
    # A message to our own window moves that remembered point to an empty corner; the real pointer
    # is not touched.
    foreach ($k in [N]::Kids($best.h)) {
        $class = New-Object Text.StringBuilder 100; [void][N]::GetClassName($k, $class, 100)
        if ("$class" -eq 'Chrome_RenderWidgetHostHWND') { [void][N]::PostMessage($k, 0x200, [IntPtr]0, [IntPtr]0x00030003) }
    }
    Pause 3
    $bitmap = New-Object Drawing.Bitmap $best.w, $best.t
    $g = [Drawing.Graphics]::FromImage($bitmap); $dc = $g.GetHdc()
    [void][N]::PrintWindow($best.h, $dc, 2); $g.ReleaseHdc($dc); $g.Dispose()
    $canvas = [N]::Canvas($bitmap)
    if ($canvas.IsEmpty) { Fail "canvas not found for $file; whole window saved"; $bitmap.Save($file) }
    else { $cut = $bitmap.Clone($canvas, $bitmap.PixelFormat); $cut.Save($file); $cut.Dispose() }
    $bitmap.Dispose()
}

# ---------------------------------------------------------------- start, model, values
function Open-Report($file) {
    $script:grabs = 0
    $script:appId = [N]::Start($exe, $file)
    Say "started Power BI, process $script:appId" | Out-Host
    $end = (Get-Date).AddSeconds(240)
    $engine = $null
    while ((Get-Date) -lt $end) {
        Pause 3
        if (-not (Get-Process -Id $script:appId -ErrorAction SilentlyContinue)) { throw 'Power BI exited' }
        $engine = Get-CimInstance Win32_Process -Filter "Name='msmdsrv.exe' AND ParentProcessId=$script:appId"
        if ($engine -and (Find $pages[0] $Type::TabItem)) { break }
    }
    if (-not $engine) { throw 'the data engine did not start' }
    Pause 25
    [void][Reflection.Assembly]::LoadFrom('C:\Program Files\Microsoft Power BI Desktop\bin\Microsoft.PowerBI.Tabular.dll')
    [void][Reflection.Assembly]::LoadFrom('C:\Program Files\Microsoft Power BI Desktop\bin\Microsoft.PowerBI.AdomdClient.dll')
    Say "title '$((Get-Process -Id $script:appId).MainWindowTitle)', focus returned $script:grabs time(s)" | Out-Host
    return (Get-NetTCPConnection -State Listen -OwningProcess $engine.ProcessId | Select-Object -First 1).LocalPort
}
function Close-Report {
    if ($script:appId) { Stop-Process -Id $script:appId -Force -ErrorAction SilentlyContinue; $script:appId = 0; Start-Sleep 10 }
}
function Update-Model($port, [bool]$refresh) {
    $server = New-Object Microsoft.AnalysisServices.Tabular.Server
    $server.Connect("localhost:$port")
    $model = $server.Databases[0].Model
    if ($refresh) {
        $model.RequestRefresh([Microsoft.AnalysisServices.Tabular.RefreshType]::Full)
        try { [void]$model.SaveChanges(); Say 'data refreshed' | Out-Host } catch { Fail "refresh: $($_.Exception.Message)" }
    }
    foreach ($table in $model.Tables) {
        if ($table.Partitions[0].State -ne 'Ready') { Fail "table $($table.Name): $($table.Partitions[0].State) $($table.Partitions[0].ErrorMessage)" }
        foreach ($m in $table.Measures) { if ($m.State -ne 'Ready' -or $m.ErrorMessage) { Fail "measure $($m.Name): $($m.ErrorMessage)" } }
    }
    $server.Disconnect()
}
function Test-Values($port, $label) {
    $connection = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection "Data Source=localhost:$port"
    $connection.Open()
    $bad = 0
    foreach ($item in $expected) {
        $value = "[$($item.measure)]"
        if ($item.format) { $value = 'FORMAT ( {0}, "{1}" )' -f $value, $item.format.Replace('"', '""') }
        $parts = @($value) + @($item.filters)
        $command = $connection.CreateCommand()
        $command.CommandText = 'EVALUATE ROW ( "v", CALCULATE ( {0} ) )' -f ($parts -join ', ')
        try {
            $reader = $command.ExecuteReader(); [void]$reader.Read(); $got = [string]$reader.GetValue(0); $reader.Close()
            if ($got -cne $item.value) { $bad++; Fail "$label $($item.id): expected '$($item.value)', got '$got'" }
        } catch { $bad++; Fail "$label $($item.id): $($_.Exception.Message)" }
    }
    $connection.Close()
    Say "$label values: $($expected.Count - $bad) of $($expected.Count) match" | Out-Host
}

# ---------------------------------------------------------------- save and controls
function Save-Pbix {
    $temp = "$Work\email_campaign_executive.pbix"
    $started = Get-Date
    foreach ($step in @(@('File', $Type::TabItem), @('Save as', $Type::TabItem), @('Browse this device', $Type::Button))) {
        if (-not (Invoke-Named $step[0] $step[1] 6)) { Fail "save: '$($step[0])' not found"; return $null }
    }
    $edit = $null; $combo = $null; $button = $null
    foreach ($h in [N]::Of($script:appId)) {
        $class = New-Object Text.StringBuilder 100; [void][N]::GetClassName($h, $class, 100)
        if ("$class" -ne '#32770') { continue }
        foreach ($k in [N]::Kids($h)) {
            $c = New-Object Text.StringBuilder 100; [void][N]::GetClassName($k, $c, 100)
            if ("$c" -eq 'Edit' -and [N]::GetDlgCtrlID($k) -eq 1001) { $edit = $k }
            if ("$c" -eq 'Button' -and [N]::GetDlgCtrlID($k) -eq 1) { $button = $k }
            if ("$c" -eq 'ComboBox') {
                $count = [N]::Msg($k, 0x146, [IntPtr]::Zero, $null).ToInt32()
                for ($j = 0; $j -lt $count; $j++) {
                    $t = New-Object Text.StringBuilder 500; [void][N]::Msg($k, 0x148, [IntPtr]$j, $t)
                    if ("$t" -match '\*\.pbix\)') { $combo = $k; $index = $j }
                }
            }
        }
    }
    if (-not ($edit -and $combo -and $button)) { Fail 'save: the Save As dialog was not recognised'; return $null }
    # choose the .pbix type by messaging the drop-down list of our own dialog
    [void][N]::Msg($combo, 0x14F, [IntPtr]1, $null); Start-Sleep 1
    $list = [N]::ListOf($combo)
    $height = [N]::Msg($list, 0x1A1, [IntPtr]0, $null).ToInt32()
    $point = [IntPtr]((($index * $height + [int]($height / 2)) -shl 16) -bor 20)
    [void][N]::PostMessage($list, 0x200, [IntPtr]0, $point); Start-Sleep -Milliseconds 300
    [void][N]::PostMessage($list, 0x201, [IntPtr]1, $point); [void][N]::PostMessage($list, 0x202, [IntPtr]0, $point); Pause 3
    [void][N]::SetText($edit, 0x0C, [IntPtr]::Zero, $temp); Start-Sleep 1
    [void][N]::PostMessage($button, 0xF5, [IntPtr]0, [IntPtr]0); Pause 45
    # the dialog can ignore the typed folder, so also look next to the project
    $found = @($temp, (Join-Path (Split-Path $project) 'email_campaign_executive.pbix')) |
        Where-Object { (Test-Path $_) -and (Get-Item $_).LastWriteTime -ge $started } | Select-Object -First 1
    if (-not $found) { Fail 'save: no new .pbix was written'; return $null }
    Say "saved $((Get-Item $found).Length) bytes" | Out-Host
    return $found     # Power BI holds this file open until it is closed
}
function Select-Item($names, $item) {
    $box = $null
    foreach ($name in $names) { $box = Find $name $Type::ComboBox; if ($box) { $used = $name; break } }
    if (-not $box) { Fail "control '$($names[0])' not found"; return }
    $open = $box.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
    if ("$($open.Current.ExpandCollapseState)" -ne 'Expanded') { $open.Expand() }
    Pause 3
    $list = Find $used $Type::List
    if (-not $list) { Fail "control '$used': the list did not open"; return }
    $byName = New-Object System.Windows.Automation.PropertyCondition($A::NameProperty, $item)
    $entry = $list.FindFirst($Sub, $byName)
    if (-not $entry) {   # long lists only hold the visible items: scroll until it appears
        $walker = [System.Windows.Automation.TreeWalker]::RawViewWalker
        $node = $walker.GetParent($list.FindFirst($Sub, (New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, $Type::ListItem))))
        $scroll = $null
        for ($i = 0; $i -lt 3 -and $node; $i++) {
            if ($node.TryGetCurrentPattern([System.Windows.Automation.ScrollPattern]::Pattern, [ref]$scroll)) { break }
            $node = $walker.GetParent($node)
        }
        if ($scroll -and $scroll.Current.VerticallyScrollable) {
            foreach ($percent in 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100) {
                $scroll.SetScrollPercent(-1, $percent); Pause 1
                $entry = $list.FindFirst($Sub, $byName); if ($entry) { break }
            }
        }
    }
    if (-not $entry) { Fail "control '$used': no item '$item'"; return }
    $entry.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); Pause 4
    # the visual redraws after a choice, so find the box again before closing its list
    $box = Find $used $Type::ComboBox
    if ($box) {
        $open = $box.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
        if ("$($open.Current.ExpandCollapseState)" -eq 'Expanded') { $open.Collapse(); Pause 2 }
    }
    Say "set $used to $item" | Out-Host
}

# ---------------------------------------------------------------- the stages
function Assert-CanStart {
    if (Get-Process PBIDesktop -ErrorAction SilentlyContinue) { throw 'Power BI is already open; it was not started by this check, so it is left alone.' }
    $free = [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1024)
    if ($free -lt $MinFreeMB) { throw "only $free MB of memory free" }
}
function Keep-Process { Set-Content $state "$script:appId" }
function Join-Process {
    if (-not (Test-Path $state)) { throw 'no Power BI process from an earlier stage' }
    $script:appId = [int](Get-Content $state)
    $script:grabs = 2
    $app = Get-Process -Id $script:appId -ErrorAction SilentlyContinue
    if (-not $app -or $app.ProcessName -ne 'PBIDesktop') { throw "process $script:appId is not the Power BI started earlier" }
    $engine = Get-CimInstance Win32_Process -Filter "Name='msmdsrv.exe' AND ParentProcessId=$script:appId"
    [void][Reflection.Assembly]::LoadFrom('C:\Program Files\Microsoft Power BI Desktop\bin\Microsoft.PowerBI.Tabular.dll')
    [void][Reflection.Assembly]::LoadFrom('C:\Program Files\Microsoft Power BI Desktop\bin\Microsoft.PowerBI.AdomdClient.dll')
    return (Get-NetTCPConnection -State Listen -OwningProcess $engine.ProcessId | Select-Object -First 1).LocalPort
}

function Invoke-Open {
    Assert-CanStart
    Say 'launch 1: the project'
    $port = Open-Report $project
    Keep-Process
    Update-Model $port $true
    if (Invoke-Named 'Refresh now' $Type::Button 40) { Say "pressed 'Refresh now'" }
    Test-Values $port 'project'
    Save-PageImages
}

function Save-PageImages {
    for ($n = 0; $n -lt $pages.Count; $n++) {
        Show-Page $pages[$n]
        Capture "$Work\executive_page_$($n + 1).png"
    }
    Show-Page $pages[0]
}

function Invoke-Save {
    [void](Join-Process)
    Show-Page $pages[0]
    $saved = Save-Pbix
    if (-not $saved) { return }
    Close-Report
    Move-Item -Force $saved $target     # no second copy is left in the project
    for ($n = 1; $n -le $pages.Count; $n++) { Copy-Item -Force "$Work\executive_page_$n.png" $figures }
    Say "saved $target and $($pages.Count) page images"
}

function Invoke-Reopen {
    Assert-CanStart
    Say 'launch 2: the saved file'
    $port = Open-Report $target
    Keep-Process
    Update-Model $port $false          # no refresh: the file must already hold the data
    Test-Values $port 'saved file'
    Capture "$Work\reopened_page_1.png"
}

$pairs = @(@('24%', '$0.04'), @('20%', '$0.50'), @('60%', '$0.01'), @('60%', '$0.50'), @('40%', '$0.10'))
$groupings = 'Past-year spend', 'Past channel', 'Area', 'New or established', 'Past category', 'Months since purchase'

function Invoke-Controls {
    [void](Join-Process)
    Show-Page 'Profitability'
    foreach ($pair in $pairs) {
        Select-Item @('Margin') $pair[0]
        Select-Item @('Email cost') $pair[1]
        Capture ("$Work\control_{0}_{1}.png" -f $pair[0].TrimEnd('%'), $pair[1].TrimStart('$').Replace('.', ''))
    }
    Show-Page 'Customer groups'
    foreach ($grouping in $groupings) {     # the starting grouping is last, so it is restored
        Select-Item @('Customer grouping', 'dimension_label') $grouping
        Capture ("$Work\group_{0}.png" -f $grouping.Replace(' ', '_'))
    }
    Show-Page $pages[0]
}

function Show-OnScreen {
    [void](Join-Process)
    foreach ($h in [N]::Of($script:appId)) {
        $r = New-Object N+R; [void][N]::GetWindowRect($h, [ref]$r)
        # no move in z-order, no activation
        [void][N]::ShowWindow($h, 4)
        if ($r.L -le -5000) {   # put it back over the work area without activating it
            $area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
            $width = [Math]::Min($r.Rt - $r.L, $area.Width); $height = [Math]::Min($r.B - $r.T, $area.Height)
            [void][N]::SetWindowPos($h, [IntPtr]::Zero, $area.X, $area.Y, $width, $height, 0x14)
        }
    }
    Say "Power BI $script:appId left open on screen"
}

try {
    switch ($Stage) {
        'Open' { Invoke-Open }
        'Pages' { [void](Join-Process); Save-PageImages }
        'Save' { Invoke-Save }
        'Reopen' { Invoke-Reopen }
        'Controls' { Invoke-Controls }
        'Show' { Show-OnScreen }
        'Close' { [void](Join-Process); Close-Report }
        'All' {
            Invoke-Open
            if ($script:problems.Count) { Close-Report; throw 'launch 1 found problems; project files left unchanged' }
            Invoke-Save
            if ($script:problems.Count) { Close-Report; throw 'saving failed' }
            Invoke-Reopen
            Invoke-Controls
            Show-OnScreen
        }
    }
}
catch { Fail "stopped: $($_.Exception.Message) (line $($_.InvocationInfo.ScriptLineNumber))" }

if ($script:problems.Count -eq 0) { Say "$Stage PASSED." }
else { Say "$Stage found $($script:problems.Count) PROBLEM(S)."; $script:problems }
Say "log and captures: $Work  (look at the captures for cut-off text before accepting)"
exit [int]($script:problems.Count -gt 0)
