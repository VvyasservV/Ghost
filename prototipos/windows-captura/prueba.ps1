# Ventana transparente que pide a Windows quedar fuera de las capturas (WDA_EXCLUDEFROMCAPTURE).
# No instala nada, no usa la red y no guarda ninguna imagen.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase, System.Drawing

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class GhostCaptura {
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SetWindowDisplayAffinity(IntPtr ventana, uint modo);
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool GetWindowDisplayAffinity(IntPtr ventana, out uint modo);
}
'@

[xml]$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Prueba de Ghost" Width="460" SizeToContent="Height" WindowStyle="None" ResizeMode="NoResize"
        AllowsTransparency="True" Background="Transparent" Topmost="True" WindowStartupLocation="CenterScreen">
  <Border Background="#B3541826" BorderBrush="#66F096A6" BorderThickness="1" CornerRadius="12" Padding="16">
    <StackPanel>
      <StackPanel Orientation="Horizontal">
        <Rectangle x:Name="Marca" Width="24" Height="24" Fill="#FFFF00FF" Margin="0,0,10,0"/>
        <TextBlock Text="Esto solo lo deberías ver tú" Foreground="White" FontSize="18" FontWeight="SemiBold" VerticalAlignment="Center"/>
      </StackPanel>
      <TextBlock x:Name="Estado" Foreground="White" FontSize="13" TextWrapping="Wrap" Margin="0,12,0,0"/>
      <TextBlock x:Name="Resultado" Foreground="#FFF3B3BD" FontSize="13" TextWrapping="Wrap" Margin="0,6,0,12"/>
      <WrapPanel>
        <Button x:Name="Alternar" Padding="10,5" Margin="0,0,8,0"/>
        <Button x:Name="Comprobar" Content="Comprobar en este equipo" Padding="10,5" Margin="0,0,8,0"/>
        <Button x:Name="Cerrar" Content="Cerrar" Padding="10,5"/>
      </WrapPanel>
    </StackPanel>
  </Border>
</Window>
'@

$ventana = [Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $xaml))
$marca = $ventana.FindName('Marca')
$estado = $ventana.FindName('Estado')
$resultado = $ventana.FindName('Resultado')
$alternar = $ventana.FindName('Alternar')
$comprobar = $ventana.FindName('Comprobar')
$cerrar = $ventana.FindName('Cerrar')

$script:oculta = $false
$version = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').CurrentBuild

function Cambiar([bool]$ocultar) {
    $id = (New-Object System.Windows.Interop.WindowInteropHelper $ventana).Handle
    $modo = [uint32]0
    if ($ocultar) { $modo = [uint32]0x11 }
    $bien = [GhostCaptura]::SetWindowDisplayAffinity($id, $modo)
    $fallo = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
    $real = [uint32]0
    [void][GhostCaptura]::GetWindowDisplayAffinity($id, [ref]$real)
    $script:oculta = ($real -eq 0x11)
    if (-not $bien) { $estado.Text = "Windows rechazó el cambio (error $fallo, compilación $version)." }
    elseif ($script:oculta) { $estado.Text = "Oculta en las capturas: SÍ (compilación $version)." }
    else { $estado.Text = "Oculta en las capturas: NO (compilación $version). Los demás deberían verla." }
    if ($script:oculta) { $alternar.Content = 'Dejar que se vea' } else { $alternar.Content = 'Ocultar' }
    $resultado.Text = ''
}

# Lee un solo píxel, el centro del cuadro magenta, como lo haría un programa que captura la pantalla.
function Mirar {
    $centro = $marca.PointToScreen((New-Object System.Windows.Point ($marca.ActualWidth / 2), ($marca.ActualHeight / 2)))
    $imagen = New-Object System.Drawing.Bitmap 1, 1
    $lienzo = [System.Drawing.Graphics]::FromImage($imagen)
    try {
        $lienzo.CopyFromScreen([int]$centro.X, [int]$centro.Y, 0, 0, $imagen.Size)
        $c = $imagen.GetPixel(0, 0)
    } finally { $lienzo.Dispose(); $imagen.Dispose() }
    $seVe = ($c.R -gt 200 -and $c.G -lt 60 -and $c.B -gt 200)
    if ($seVe) { $resultado.Text = 'Una captura de este equipo SÍ ve la ventana.' }
    elseif (($c.R + $c.G + $c.B) -eq 0) { $resultado.Text = 'La captura no ve la ventana, pero ahí sale negro. Repite con algo claro detrás.' }
    else { $resultado.Text = 'Una captura de este equipo NO ve la ventana: sale lo que hay detrás.' }
}

$ventana.Add_SourceInitialized({ Cambiar $true })
$ventana.Add_MouseLeftButtonDown({ $ventana.DragMove() })
$alternar.Add_Click({ Cambiar (-not $script:oculta) })
$comprobar.Add_Click({ try { Mirar } catch { $resultado.Text = "No pude capturar: $($_.Exception.Message)" } })
$cerrar.Add_Click({ $ventana.Close() })
[void]$ventana.ShowDialog()
