# Evening nudge for the 7-day wish diary: a Windows notification; clicking it opens the
# diary. Run by the "Athena wish diary reminder" task, which removes itself after the week.
$diary = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Athena Wish Diary.md"
$uri = ([Uri]$diary).AbsoluteUri
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml(@"
<toast activationType="protocol" launch="$uri" duration="long">
  <visual><binding template="ToastGeneric">
    <text>Athena wish diary</text>
    <text>2 minutes: fill in today's wishes (where, doing, worth) and the end-of-day questions.</text>
  </binding></visual>
  <actions><action content="Open the diary" activationType="protocol" arguments="$uri"/></actions>
</toast>
"@)
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show(
    [Windows.UI.Notifications.ToastNotification]::new($xml))
