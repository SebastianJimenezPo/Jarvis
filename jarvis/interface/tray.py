import os
from PySide6.QtCore import QTimer, QObject, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
from .diagnostics import ResourceSampler, write_report
from jarvis.system.windows_events import WindowsEvents
from jarvis.core.events import Kind


def voice_name(config):
    if config.tts_backend == 'piper':
        return 'Piper'
    if config.elevenlabs_voice_id == 'JBFqnCBsd6RMkjVDRZzb':
        return 'George (ElevenLabs)'
    return 'ElevenLabs'


def session_notice(reason, error=None):
    # Only fixed messages reach Windows notifications, never transcripts or exceptions.
    if reason == 'stt_turn_too_long':
        return 'La orden superó el tiempo de captura. La descarté. Llama a Jarvis y repítela en partes.'
    if reason == 'stt_quota':
        return 'Se alcanzó el límite de transcripción. Inténtalo más tarde.'
    if reason == 'stt_authentication':
        return 'No pude acceder a la transcripción. Revisa la credencial de Groq.'
    if reason.startswith('stt_') and reason != 'stt_cancelled':
        return 'No pude transcribir la orden. Llama a Jarvis e inténtalo de nuevo.'
    if reason == 'voice_error' and isinstance(error, str) and error.startswith('TTS: '):
        if error == 'TTS: quota':
            return 'Se alcanzó el límite de voz de ElevenLabs.'
        if error == 'TTS: free_plan_required':
            return 'La voz remota está desactivada porque ElevenLabs no confirmó un plan gratuito.'
        if error == 'TTS: authentication':
            return 'No pude acceder a la voz. Revisa la credencial de ElevenLabs.'
        if error != 'TTS: cancelled':
            return 'No pude completar la respuesta de voz. Vuelve a llamar a Jarvis.'
    return ''


class StateBridge(QObject):
    changed = Signal(str)
    voice_changed = Signal(str)
    notice = Signal(str)


def run(manager, root, exit_after=None):
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        raise RuntimeError("No está disponible la bandeja de Windows")
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor("transparent"))
    painter = QPainter(pixmap)
    painter.setBrush(QColor("#28b8cf"))
    painter.drawEllipse(3, 3, 26, 26)
    painter.end()
    tray = QSystemTrayIcon(QIcon(pixmap), app)
    menu = QMenu()
    status = menu.addAction("STARTING")
    status.setEnabled(False)
    voice = manager.voice.config
    is_next = voice.dialogue_profile == 'next'
    profile = 'Next' if is_next else 'Legacy'
    if is_next and voice.next_remote:
        profile += ' · Groq'
    audio_status = menu.addAction('')
    audio_status.setEnabled(False)
    def refresh_profile():
        current = manager.voice.config
        output = voice_name(current) if current.tts_enabled else 'Voz desactivada'
        audio_status.setText(f'{profile} · {current.engine} · {output}')
    refresh_profile()
    menu.aboutToShow.connect(refresh_profile)
    actions = {}
    for label, command in [("Pausar escucha", "pause"), ("Reanudar / reintentar", "resume"),
                           ("Probar activación manual", "wake")]:
        action = menu.addAction(label)
        action.triggered.connect(lambda checked=False, c=command: manager.command(c))
        actions[command] = action
    sampler = ResourceSampler()
    def diagnostics():
        path = write_report(root, {**manager.snapshot(), "resources": sampler.report()})
        os.startfile(path)
    menu.addAction("Abrir diagnósticos", diagnostics)
    menu.addAction("Abrir ubicación de registros", lambda: os.startfile(root / "logs"))
    menu.addSeparator()
    test_label = 'Probar voz ' + voice_name(voice)
    if voice.tts_backend == 'elevenlabs':
        test_label += ' · usa cuota'
    for label,command in [(test_label,'test_tts'),('Activar / desactivar respuestas habladas','toggle_tts'),
                          ('Repetir reconocimiento (diagnóstico)','toggle_echo'),
                          ('Cancelar respuesta','cancel_response'),('Probar transcripción (habla al activar)','wake')]:
        action=menu.addAction(label)
        action.triggered.connect(lambda checked=False,c=command:manager.command(c))
    engines=menu.addMenu('Reconocimiento en esta sesión' if is_next else 'Motor de reconocimiento')
    choices = ('moonshine-small','moonshine-tiny','whisper-base','whisper-small')
    if voice.engine.startswith('groq-'):
        choices = (voice.engine, *choices)
    for engine in choices:
        action=engines.addAction(engine)
        action.triggered.connect(lambda checked=False,e=engine:manager.command('stt:'+e))
    models=menu.addMenu('Next · razonamiento (simulación)' if is_next else 'Modelo de comprensión (simulación)')
    for model in (('medium','low') if is_next else ('qwen3:1.7b','qwen3.5:2b')):
        action=models.addAction(model)
        prefix='next_reasoning:' if is_next else 'llm:'
        action.triggered.connect(lambda checked=False,m=model,p=prefix:manager.command(p+m))
    menu.addSeparator()
    menu.addAction("Salir completamente", app.quit)
    tray.setContextMenu(menu)
    events = WindowsEvents(app, manager.command, manager.config.device == "auto")
    def update(state):
        status.setText(state)
        tray.setToolTip(f"Jarvis · {profile} · {state}")
        actions["pause"].setEnabled(state in ("DORMANT", "AWAKE", "DEGRADED"))
        actions["resume"].setEnabled(state in ("PAUSED", "DEGRADED"))
        actions["wake"].setEnabled(state == "DORMANT")
        if state == "STOPPING":
            app.quit()
    bridge = StateBridge()
    bridge.changed.connect(update)
    bridge.voice_changed.connect(lambda value: status.setText('AWAKE · '+value))
    bridge.notice.connect(lambda message: tray.showMessage('Jarvis', message))
    def notify_session_end(event):
        if event.kind == Kind.SESSION_ENDED:
            message = session_notice(event.detail.get('reason', ''), manager.voice.error)
            if message:
                bridge.notice.emit(message)
    manager.bus.subscribe(notify_session_end)
    manager.bus.subscribe(lambda event: bridge.changed.emit(event.detail["state"])
                          if event.kind == Kind.STATE_CHANGED else None)
    manager.bus.subscribe(lambda event: bridge.voice_changed.emit(event.detail['voice_state'])
                          if event.kind == Kind.VOICE_STATE else None)
    resources = QTimer()
    resources.timeout.connect(sampler.sample)
    resources.start(5000)
    sampler.sample()
    manager.start()
    tray.show()
    if exit_after:
        QTimer.singleShot(round(exit_after * 1000), app.quit)
    try:
        return app.exec()
    finally:
        resources.stop()
        events.close()
        manager.stop()
        sampler.sample()
        write_report(root, {**manager.snapshot(), "resources": sampler.report()})
        tray.hide()
