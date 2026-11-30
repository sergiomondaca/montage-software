@echo off
rem Abre la ventana de Montage Sonidos sin dejar una consola abierta.
start "" pythonw -c "from montage_sonidos.cli import main; main(['ventana'])"
