import os
import sys
import subprocess
import json
import time
import threading
import urllib.request
import zipfile
import tempfile
import shutil
from pathlib import Path
from datetime import datetime

# Попытка импорта PyQt5 с автоматической установкой при необходимости
try:
    from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                                 QHBoxLayout, QPushButton, QLabel, QListWidget, 
                                 QFileDialog, QComboBox, QProgressBar, QMessageBox,
                                 QSplitter, QGroupBox, QTextEdit, QStackedWidget,
                                 QFrame, QSizePolicy, QToolButton, QCheckBox,
                                 QLineEdit, QListWidgetItem, QScrollArea, QWizard,
                                 QWizardPage, QRadioButton, QButtonGroup)
    from PyQt5.QtCore import Qt, QThread, pyqtSignal, QSize, QTimer, QSettings
    from PyQt5.QtGui import (QFont, QIcon, QPalette, QColor, QPixmap, 
                             QLinearGradient, QPainter, QDesktopServices)
except ImportError:
    print("PyQt5 не установлен. Устанавливаем...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "PyQt5"])
    # Перезапускаем приложение после установки
    os.execl(sys.executable, sys.executable, *sys.argv)


class InstallerThread(QThread):
    """Поток для установки FFmpeg"""
    progress_updated = pyqtSignal(int, str)
    installation_finished = pyqtSignal(bool, str)
    
    def __init__(self, install_path, add_to_path):
        super().__init__()
        self.install_path = install_path
        self.add_to_path = add_to_path
    
    def run(self):
        try:
            self.progress_updated.emit(10, "Начинаем установку FFmpeg...")
            
            # URL для скачивания FFmpeg (Windows)
            ffmpeg_url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
            
            self.progress_updated.emit(20, "Скачиваем FFmpeg...")
            
            # Создаем временную директорию
            temp_dir = tempfile.mkdtemp()
            zip_path = os.path.join(temp_dir, "ffmpeg.zip")
            
            # Скачиваем архив
            urllib.request.urlretrieve(ffmpeg_url, zip_path)
            
            self.progress_updated.emit(40, "Распаковываем FFmpeg...")
            
            # Распаковываем архив
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(temp_dir)
            
            # Находим папку с ffmpeg
            ffmpeg_extracted = None
            for item in os.listdir(temp_dir):
                if item.startswith('ffmpeg') and os.path.isdir(os.path.join(temp_dir, item)):
                    ffmpeg_extracted = os.path.join(temp_dir, item)
                    break
            
            if not ffmpeg_extracted:
                raise Exception("Не удалось найти FFmpeg в архиве")
            
            self.progress_updated.emit(60, "Копируем файлы...")
            
            # Создаем целевую директорию
            os.makedirs(self.install_path, exist_ok=True)
            
            # Копируем файлы
            for item in os.listdir(ffmpeg_extracted):
                src = os.path.join(ffmpeg_extracted, item)
                dst = os.path.join(self.install_path, item)
                if os.path.isdir(src):
                    shutil.copytree(src, dst, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, dst)
            
            self.progress_updated.emit(80, "Настраиваем PATH...")
            
            # Добавляем в PATH если нужно
            if self.add_to_path:
                self.add_to_system_path(self.install_path)
            
            self.progress_updated.emit(100, "Установка завершена!")
            self.installation_finished.emit(True, "FFmpeg успешно установлен")
            
            # Очищаем временные файлы
            shutil.rmtree(temp_dir)
            
        except Exception as e:
            self.installation_finished.emit(False, f"Ошибка установки: {str(e)}")
    
    def add_to_system_path(self, path):
        """Добавляет путь в системную переменную PATH"""
        try:
            # Для текущего сеанса
            os.environ['PATH'] = f"{path}/bin;{os.environ['PATH']}"
            
            # Для постоянного сохранения (требует прав администратора)
            if os.name == 'nt':  # Windows
                try:
                    import winreg
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 
                                      "Environment", 0, 
                                      winreg.KEY_ALL_ACCESS) as key:
                        current_path = winreg.QueryValueEx(key, "PATH")[0]
                        if path not in current_path:
                            new_path = f"{current_path};{path}/bin"
                            winreg.SetValueEx(key, "PATH", 0, 
                                            winreg.REG_EXPAND_SZ, new_path)
                except:
                    pass  # Не критично, если не получится
        except:
            pass


class FFmpegInstallerWizard(QWizard):
    """Мастер установки FFmpeg"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Установка FFmpeg")
        self.setFixedSize(600, 400)
        
        # Страница выбора пути установки
        self.path_page = QWizardPage()
        self.path_page.setTitle("Выбор пути установки")
        
        layout = QVBoxLayout()
        label = QLabel("FFmpeg не найден на вашем компьютере. Выберите путь для установки:")
        label.setWordWrap(True)
        
        path_layout = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setText(str(Path.home() / "FFmpeg"))
        self.browse_btn = QPushButton("Обзор...")
        self.browse_btn.clicked.connect(self.browse_path)
        
        path_layout.addWidget(self.path_edit)
        path_layout.addWidget(self.browse_btn)
        
        self.add_to_path = QCheckBox("Добавить FFmpeg в системный PATH")
        self.add_to_path.setChecked(True)
        
        layout.addWidget(label)
        layout.addLayout(path_layout)
        layout.addWidget(self.add_to_path)
        self.path_page.setLayout(layout)
        
        # Страница установки
        self.install_page = QWizardPage()
        self.install_page.setTitle("Установка FFmpeg")
        
        install_layout = QVBoxLayout()
        self.progress_label = QLabel("Подготовка к установке...")
        self.progress_bar = QProgressBar()
        
        install_layout.addWidget(self.progress_label)
        install_layout.addWidget(self.progress_bar)
        self.install_page.setLayout(install_layout)
        
        # Добавляем страницы
        self.addPage(self.path_page)
        self.addPage(self.install_page)
        
        # Настраиваем wizard
        self.setButtonText(QWizard.NextButton, "Установить")
        self.setButtonText(QWizard.FinishButton, "Готово")
        
        # Подключаем сигналы
        self.currentIdChanged.connect(self.page_changed)
    
    def browse_path(self):
        """Выбор пути установки"""
        path = QFileDialog.getExistingDirectory(self, "Выберите папку для установки FFmpeg")
        if path:
            self.path_edit.setText(path)
    
    def page_changed(self, id):
        """Обработчик смены страницы"""
        if id == 1:  # Страница установки
            self.start_installation()
    
    def start_installation(self):
        """Запуск установки FFmpeg"""
        self.setOption(QWizard.NoCancelButton, True)
        self.button(QWizard.NextButton).setEnabled(False)
        self.button(QWizard.BackButton).setEnabled(False)
        
        # Запускаем установку в отдельном потоке
        self.install_thread = InstallerThread(
            self.path_edit.text(),
            self.add_to_path.isChecked()
        )
        self.install_thread.progress_updated.connect(self.update_progress)
        self.install_thread.installation_finished.connect(self.installation_finished)
        self.install_thread.start()
    
    def update_progress(self, value, message):
        """Обновление прогресса установки"""
        self.progress_bar.setValue(value)
        self.progress_label.setText(message)
    
    def installation_finished(self, success, message):
        """Завершение установки"""
        if success:
            self.progress_label.setText("Установка завершена успешно!")
            self.setOption(QWizard.NoCancelButton, False)
            self.button(QWizard.FinishButton).setEnabled(True)
            QMessageBox.information(self, "Успех", message)
        else:
            self.progress_label.setText("Ошибка установки!")
            QMessageBox.critical(self, "Ошибка", message)
            self.back()


class OrangeProgressBar(QProgressBar):
    """Кастомный прогресс-бар в оранжевых тонах"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextVisible(True)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("""
            QProgressBar {
                border: 2px solid #FF7700;
                border-radius: 5px;
                text-align: center;
                background-color: #1E1E1E;
                color: #FFFFFF;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #FF5500, stop:1 #FFAA00);
                border-radius: 3px;
            }
        """)


class RoundedButton(QPushButton):
    """Стилизованная кнопка с закругленными углами"""
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #FF7700, stop:1 #FF5500);
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px;
                font-weight: bold;
                font-size: 14px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #FF8822, stop:1 #FF6622);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #DD5500, stop:1 #DD3300);
            }
            QPushButton:disabled {
                background: #444444;
                color: #888888;
            }
        """)


class ConverterThread(QThread):
    """Поток для выполнения конвертации в фоне"""
    progress_updated = pyqtSignal(int, str)
    message_emitted = pyqtSignal(str)
    conversion_finished = pyqtSignal(bool, str)
    file_progress = pyqtSignal(int, int)  # текущий, всего

    def __init__(self, commands, output_dir):
        super().__init__()
        self.commands = commands
        self.output_dir = output_dir
        self.is_running = True

    def run(self):
        try:
            total_files = len(self.commands)
            for i, (file_path, command, output_path) in enumerate(self.commands):
                if not self.is_running:
                    break
                    
                self.file_progress.emit(i + 1, total_files)
                self.message_emitted.emit(f"Конвертация: {os.path.basename(file_path)}")
                
                # Запускаем процесс конвертации
                process = subprocess.Popen(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    universal_newlines=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                )
                
                # Читаем вывод процесса для обновления прогресса
                for line in process.stdout:
                    if not self.is_running:
                        process.terminate()
                        break
                    
                    self.message_emitted.emit(line.strip())
                    
                    # Попытка извлечь прогресс из вывода FFmpeg
                    if "time=" in line and "bitrate=" in line:
                        try:
                            time_str = line.split("time=")[1].split(" ")[0]
                            h, m, s = time_str.split(':')
                            total_seconds = int(h) * 3600 + int(m) * 60 + float(s)
                            # Для демо - предполагаем 60 сек, в реальности нужно получать длительность
                            progress = int((total_seconds / 60) * 100)
                            self.progress_updated.emit(min(progress, 100), f"{progress}%")
                        except:
                            pass
                
                process.wait()
                
                if process.returncode == 0:
                    self.progress_updated.emit(100, "Готово!")
                    self.message_emitted.emit(f"Успешно: {output_path}")
                else:
                    self.message_emitted.emit(f"Ошибка конвертации. Код: {process.returncode}")
                    self.conversion_finished.emit(False, f"Ошибка при конвертации {os.path.basename(file_path)}")
                    return
            
            self.conversion_finished.emit(True, "Все файлы успешно сконвертированы!")
                
        except Exception as e:
            self.conversion_finished.emit(False, f"Исключение: {str(e)}")
    
    def stop(self):
        self.is_running = False


class FileListItem(QWidget):
    """Элемент списка файлов с иконкой и информацией"""
    def __init__(self, file_path, parent=None):
        super().__init__(parent)
        self.file_path = file_path
        self.setup_ui()
        
    def setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        
        # Иконка файла
        icon_label = QLabel()
        icon_label.setFixedSize(32, 32)
        
        # Определяем тип файла по расширению
        ext = os.path.splitext(self.file_path)[1].lower()
        if ext in ['.mp4', '.avi', '.mov', '.mkv', '.webm']:
            icon_label.setStyleSheet("background-color: #FF7700; border-radius: 5px;")
            icon_label.setText("🎬")
        elif ext in ['.mp3', '.wav', '.flac', '.aac']:
            icon_label.setStyleSheet("background-color: #FFAA00; border-radius: 5px;")
            icon_label.setText("🎵")
        elif ext in ['.png', '.jpg', '.jpeg', '.bmp', '.gif']:
            icon_label.setStyleSheet("background-color: #FF5500; border-radius: 5px;")
            icon_label.setText("🖼")
        else:
            icon_label.setStyleSheet("background-color: #666666; border-radius: 5px;")
            icon_label.setText("📄")
            
        icon_label.setAlignment(Qt.AlignCenter)
        
        # Информация о файле
        file_info = QVBoxLayout()
        name_label = QLabel(os.path.basename(self.file_path))
        name_label.setStyleSheet("color: white; font-weight: bold;")
        
        path_label = QLabel(os.path.dirname(self.file_path))
        path_label.setStyleSheet("color: #AAAAAA; font-size: 10px;")
        
        file_info.addWidget(name_label)
        file_info.addWidget(path_label)
        
        layout.addWidget(icon_label)
        layout.addLayout(file_info)
        layout.addStretch()
        
        self.setStyleSheet("""
            FileListItem {
                background-color: #2A2A2A;
                border-radius: 5px;
                border: 1px solid #444444;
            }
            FileListItem:hover {
                background-color: #333333;
            }
        """)


class ConverterApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("File Converter - Swiss Knife")
        self.setGeometry(100, 100, 1200, 700)
        self.setMinimumSize(1000, 600)
        
        # Настройки приложения
        self.settings = QSettings("SwissKnife", "FileConverter")
        
        # Проверяем наличие FFmpeg
        if not self.check_ffmpeg():
            self.show_ffmpeg_installer()
            return
        
        self.init_ui()
    
    def init_ui(self):
        """Инициализация интерфейса"""
        # Центральный виджет и основной layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)
        
        # Создаем разделитель
        splitter = QSplitter(Qt.Horizontal)
        
        # Левая панель - выбор файлов и форматов
        left_panel = QWidget()
        left_panel.setMaximumWidth(400)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        
        # Заголовок приложения
        title_frame = QFrame()
        title_frame.setStyleSheet("background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FF5500, stop:1 #FFAA00); border-radius: 8px;")
        title_layout = QHBoxLayout(title_frame)
        
        title_icon = QLabel("🔄")
        title_icon.setStyleSheet("font-size: 24px; padding: 5px;")
        
        title_text = QLabel("File Converter - Swiss Knife")
        title_text.setStyleSheet("color: white; font-weight: bold; font-size: 18px;")
        
        title_layout.addWidget(title_icon)
        title_layout.addWidget(title_text)
        title_layout.addStretch()
        
        # Группа выбора файлов
        file_group = QGroupBox("Файлы для конвертации")
        file_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                color: #FF7700;
                border: 2px solid #444444;
                border-radius: 8px;
                margin-top: 1ex;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
        """)
        file_layout = QVBoxLayout(file_group)
        
        # Кнопки управления файлами
        file_buttons_layout = QHBoxLayout()
        self.add_file_btn = RoundedButton("Добавить файлы")
        self.add_file_btn.clicked.connect(self.add_files)
        self.add_folder_btn = RoundedButton("Добавить папку")
        self.add_folder_btn.clicked.connect(self.add_folder)
        self.clear_btn = RoundedButton("Очистить список")
        self.clear_btn.clicked.connect(self.clear_files)
        
        file_buttons_layout.addWidget(self.add_file_btn)
        file_buttons_layout.addWidget(self.add_folder_btn)
        file_buttons_layout.addWidget(self.clear_btn)
        
        # Список файлов
        self.file_list = QListWidget()
        self.file_list.setStyleSheet("""
            QListWidget {
                background-color: #1E1E1E;
                border: 1px solid #444444;
                border-radius: 5px;
                color: white;
            }
            QListWidget::item {
                border-bottom: 1px solid #333333;
                padding: 5px;
            }
            QListWidget::item:selected {
                background-color: #FF7700;
                color: white;
            }
        """)
        
        file_layout.addLayout(file_buttons_layout)
        file_layout.addWidget(self.file_list)
        
        # Группа настроек конвертации
        settings_group = QGroupBox("Настройки конвертации")
        settings_group.setStyleSheet(file_group.styleSheet())
        settings_layout = QVBoxLayout(settings_group)
        
        # Выбор формата
        format_layout = QHBoxLayout()
        format_layout.addWidget(QLabel("Формат:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(["MP4 (H.264)", "MP3", "AVI", "WEBM", "GIF", "PNG", "JPG"])
        self.format_combo.setStyleSheet("""
            QComboBox {
                background-color: #2A2A2A;
                color: white;
                border: 1px solid #444444;
                border-radius: 4px;
                padding: 5px;
            }
            QComboBox:hover {
                border: 1px solid #FF7700;
            }
            QComboBox::drop-down {
                border: none;
            }
        """)
        format_layout.addWidget(self.format_combo)
        format_layout.addStretch()
        
        # Выбор качества
        quality_layout = QHBoxLayout()
        quality_layout.addWidget(QLabel("Качество:"))
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(["Высокое", "Среднее", "Низкое"])
        self.quality_combo.setStyleSheet(self.format_combo.styleSheet())
        quality_layout.addWidget(self.quality_combo)
        quality_layout.addStretch()
        
        # Папка назначения
        output_layout = QHBoxLayout()
        output_layout.addWidget(QLabel("Папка:"))
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Выберите папку для сохранения...")
        self.output_edit.setStyleSheet("""
            QLineEdit {
                background-color: #2A2A2A;
                color: white;
                border: 1px solid #444444;
                border-radius: 4px;
                padding: 5px;
            }
            QLineEdit:hover {
                border: 1px solid #FF7700;
            }
        """)
        self.output_btn = QToolButton()
        self.output_btn.setText("...")
        self.output_btn.setStyleSheet("QToolButton { background-color: #FF7700; color: white; border: none; border-radius: 4px; }")
        self.output_btn.clicked.connect(self.select_output_folder)
        output_layout.addWidget(self.output_edit)
        output_layout.addWidget(self.output_btn)
        
        # Дополнительные опции
        self.overwrite_cb = QCheckBox("Перезаписывать существующие файлы")
        self.overwrite_cb.setStyleSheet("QCheckBox { color: white; } QCheckBox::indicator { width: 15px; height: 15px; }")
        
        settings_layout.addLayout(format_layout)
        settings_layout.addLayout(quality_layout)
        settings_layout.addLayout(output_layout)
        settings_layout.addWidget(self.overwrite_cb)
        
        # Кнопка конвертации
        self.convert_btn = RoundedButton("Начать конвертацию")
        self.convert_btn.clicked.connect(self.start_conversion)
        
        # Добавляем элементы на левую панель
        left_layout.addWidget(title_frame)
        left_layout.addWidget(file_group)
        left_layout.addWidget(settings_group)
        left_layout.addWidget(self.convert_btn)
        left_layout.addStretch()
        
        # Правая панель - прогресс и логи
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        
        # Статус конвертации
        status_frame = QFrame()
        status_frame.setStyleSheet("background-color: #2A2A2A; border-radius: 8px;")
        status_layout = QVBoxLayout(status_frame)
        
        self.status_label = QLabel("Готов к работе")
        self.status_label.setStyleSheet("color: #FFAA00; font-weight: bold; font-size: 14px;")
        
        self.file_progress_label = QLabel("")
        self.file_progress_label.setStyleSheet("color: #AAAAAA;")
        
        self.progress_bar = OrangeProgressBar()
        
        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.file_progress_label)
        status_layout.addWidget(self.progress_bar)
        
        # Лог выполнения
        log_group = QGroupBox("Лог выполнения")
        log_group.setStyleSheet(file_group.styleSheet())
        log_layout = QVBoxLayout(log_group)
        
        self.log_text = QTextEdit()
        self.log_text.setStyleSheet("""
            QTextEdit {
                background-color: #1E1E1E;
                color: #CCCCCC;
                border: 1px solid #444444;
                border-radius: 5px;
                font-family: 'Courier New';
                font-size: 10pt;
            }
        """)
        self.log_text.setReadOnly(True)
        
        log_buttons_layout = QHBoxLayout()
        self.clear_log_btn = RoundedButton("Очистить лог")
        self.clear_log_btn.clicked.connect(self.clear_log)
        self.open_output_btn = RoundedButton("Открыть папку")
        self.open_output_btn.clicked.connect(self.open_output_folder)
        self.ffmpeg_btn = RoundedButton("Установить FFmpeg")
        self.ffmpeg_btn.clicked.connect(self.show_ffmpeg_installer)
        
        log_buttons_layout.addWidget(self.clear_log_btn)
        log_buttons_layout.addWidget(self.open_output_btn)
        log_buttons_layout.addWidget(self.ffmpeg_btn)
        log_buttons_layout.addStretch()
        
        log_layout.addWidget(self.log_text)
        log_layout.addLayout(log_buttons_layout)
        
        # Добавляем элементы на правую панель
        right_layout.addWidget(status_frame)
        right_layout.addWidget(log_group)
        
        # Добавляем панели в разделитель
        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([400, 800])
        
        main_layout.addWidget(splitter)
        
        # Инициализируем переменные
        self.files = []
        self.converter_thread = None
        
        # Загружаем настройки
        self.load_settings()
        
        # Таймер для периодической проверки состояния
        self.status_timer = QTimer()
        self.status_timer.timeout.connect(self.update_status)
        self.status_timer.start(1000)
        
        self.log_message("✓ Приложение запущено успешно")
        self.log_message("✓ FFmpeg обнаружен в системе")
    
    def check_ffmpeg(self):
        """Проверяет наличие FFmpeg в системе"""
        try:
            result = subprocess.run(["ffmpeg", "-version"], 
                                  capture_output=True, 
                                  text=True, 
                                  timeout=5)
            return result.returncode == 0
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
            return False
    
    def show_ffmpeg_installer(self):
        """Показывает мастер установки FFmpeg"""
        self.installer_wizard = FFmpegInstallerWizard(self)
        self.installer_wizard.finished.connect(self.on_installer_finished)
        self.installer_wizard.show()
    
    def on_installer_finished(self, result):
        """Обработчик завершения установки FFmpeg"""
        if result == QWizard.Accepted and self.check_ffmpeg():
            self.init_ui()
        else:
            QMessageBox.warning(self, "Внимание", 
                               "FFmpeg не установлен. Конвертация будет невозможна.")
    
    def update_status(self):
        """Обновляет статус приложения"""
        if self.converter_thread and self.converter_thread.isRunning():
            self.status_label.setText("Выполняется конвертация...")
            self.convert_btn.setEnabled(False)
        else:
            if self.files:
                self.status_label.setText(f"Готов к конвертации ({len(self.files)} файлов)")
            else:
                self.status_label.setText("Готов к работе")
            self.convert_btn.setEnabled(bool(self.files) and self.check_ffmpeg())
    
    def load_settings(self):
        """Загружает настройки приложения"""
        # Загрузка последней папки вывода
        output_dir = self.settings.value("output_dir", "")
        if output_dir and os.path.exists(output_dir):
            self.output_edit.setText(output_dir)
        else:
            # Папка по умолчанию
            default_dir = os.path.join(os.path.expanduser("~"), "ConvertedFiles")
            if not os.path.exists(default_dir):
                os.makedirs(default_dir)
            self.output_edit.setText(default_dir)
        
        # Загрузка других настроек
        self.overwrite_cb.setChecked(self.settings.value("overwrite", False, type=bool))
        self.format_combo.setCurrentIndex(self.settings.value("format", 0, type=int))
        self.quality_combo.setCurrentIndex(self.settings.value("quality", 0, type=int))
    
    def save_settings(self):
        """Сохраняет настройки приложения"""
        self.settings.setValue("output_dir", self.output_edit.text())
        self.settings.setValue("overwrite", self.overwrite_cb.isChecked())
        self.settings.setValue("format", self.format_combo.currentIndex())
        self.settings.setValue("quality", self.quality_combo.currentIndex())
    
    def add_files(self):
        """Добавляет файлы для конвертации"""
        file_dialog = QFileDialog()
        file_paths, _ = file_dialog.getOpenFileNames(
            self, "Выберите файлы для конвертации", "", 
            "Все файлы (*);;Видео (*.mp4 *.avi *.mov *.mkv *.webm);;Аудио (*.mp3 *.wav *.flac *.aac);;Изображения (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        
        self.add_file_paths(file_paths)
    
    def add_folder(self):
        """Добавляет все файлы из папки"""
        folder = QFileDialog.getExistingDirectory(self, "Выберите папку с файлами")
        if folder:
            file_paths = []
            for ext in ["*.mp4", "*.avi", "*.mov", "*.mkv", "*.webm", 
                       "*.mp3", "*.wav", "*.flac", "*.aac",
                       "*.png", "*.jpg", "*.jpeg", "*.bmp", "*.gif"]:
                file_paths.extend(Path(folder).glob(f"**/{ext}"))
            
            self.add_file_paths([str(f) for f in file_paths])
    
    def add_file_paths(self, file_paths):
        """Добавляет файлы по путям"""
        for file_path in file_paths:
            if file_path not in self.files:
                self.files.append(file_path)
                
                # Создаем кастомный элемент списка
                list_item = QListWidgetItem(self.file_list)
                item_widget = FileListItem(file_path)
                list_item.setSizeHint(item_widget.sizeHint())
                self.file_list.addItem(list_item)
                self.file_list.setItemWidget(list_item, item_widget)
        
        self.log_message(f"Добавлено файлов: {len(file_paths)}")
        self.update_status()
    
    def clear_files(self):
        """Очищает список файлов"""
        self.files.clear()
        self.file_list.clear()
        self.log_message("Список файлов очищен")
        self.update_status()
    
    def select_output_folder(self):
        """Выбирает папку для сохранения"""
        folder = QFileDialog.getExistingDirectory(self, "Выберите папку для сохранения")
        if folder:
            self.output_edit.setText(folder)
    
    def open_output_folder(self):
        """Открывает папку с результатами"""
        output_dir = self.output_edit.text()
        if os.path.exists(output_dir):
            QDesktopServices.openUrl(f"file:///{output_dir}")
        else:
            QMessageBox.warning(self, "Ошибка", "Папка назначения не существует!")
    
    def clear_log(self):
        """Очищает лог"""
        self.log_text.clear()
        self.log_message("Лог очищен")
    
    def start_conversion(self):
        """Запускает процесс конвертации"""
        if not self.files:
            QMessageBox.warning(self, "Ошибка", "Не выбраны файлы для конвертации")
            return
        
        if not self.check_ffmpeg():
            QMessageBox.warning(self, "Ошибка", "FFmpeg не найден. Установите FFmpeg для продолжения.")
            self.show_ffmpeg_installer()
            return
        
        output_dir = self.output_edit.text()
        if not output_dir:
            QMessageBox.warning(self, "Ошибка", "Не выбрана папка для сохранения")
            return
        
        # Создаем папку для результатов, если её нет
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)
        
        # Получаем настройки конвертации
        format_index = self.format_combo.currentIndex()
        quality_index = self.quality_combo.currentIndex()
        overwrite = self.overwrite_cb.isChecked()
        
        # Формируем команды для конвертации
        commands = []
        for file_path in self.files:
            output_file = self.get_output_path(file_path, format_index, output_dir)
            
            # Проверяем, существует ли уже файл
            if os.path.exists(output_file) and not overwrite:
                self.log_message(f"Пропускаем {os.path.basename(file_path)} - файл уже существует")
                continue
            
            command = self.build_conversion_command(file_path, output_file, format_index, quality_index)
            commands.append((file_path, command, output_file))
        
        if not commands:
            QMessageBox.information(self, "Информация", "Нет файлов для конвертации (все файлы уже существуют)")
            return
        
        # Сохраняем настройки
        self.save_settings()
        
        # Запускаем поток конвертации
        self.converter_thread = ConverterThread(commands, output_dir)
        self.converter_thread.progress_updated.connect(self.update_progress)
        self.converter_thread.message_emitted.connect(self.log_message)
        self.converter_thread.conversion_finished.connect(self.conversion_finished)
        self.converter_thread.file_progress.connect(self.update_file_progress)
        self.converter_thread.start()
        
        self.log_message(f"Начата конвертация {len(commands)} файлов...")
    
    def get_output_path(self, input_file, format_index, output_dir):
        """Генерирует путь для выходного файла"""
        name, ext = os.path.splitext(os.path.basename(input_file))
        
        format_extensions = {
            0: ".mp4",  # MP4
            1: ".mp3",  # MP3
            2: ".avi",  # AVI
            3: ".webm", # WEBM
            4: ".gif",  # GIF
            5: ".png",  # PNG
            6: ".jpg"   # JPG
        }
        
        output_ext = format_extensions.get(format_index, ".mp4")
        output_name = f"{name}_converted{output_ext}"
        return os.path.join(output_dir, output_name)
    
    def build_conversion_command(self, input_file, output_file, format_index, quality_index):
        """Строит команду для конвертации на основе выбранных параметров"""
        # Базовая команда FFmpeg
        command = ["ffmpeg", "-i", input_file]
        
        # Параметры в зависимости от формата и качества
        if format_index == 0:  # MP4 (H.264)
            command.extend(["-c:v", "libx264"])
            if quality_index == 0:    # Высокое
                command.extend(["-crf", "18", "-preset", "slow"])
            elif quality_index == 1:  # Среднее
                command.extend(["-crf", "23", "-preset", "medium"])
            else:                     # Низкое
                command.extend(["-crf", "28", "-preset", "fast"])
            command.extend(["-c:a", "aac", "-b:a", "128k"])
        
        elif format_index == 1:  # MP3
            command.extend(["-vn"])  # Без видео
            if quality_index == 0:    # Высокое
                command.extend(["-b:a", "320k"])
            elif quality_index == 1:  # Среднее
                command.extend(["-b:a", "192k"])
            else:                     # Низкое
                command.extend(["-b:a", "128k"])
        
        elif format_index == 2:  # AVI
            command.extend(["-c:v", "mpeg4", "-qscale:v", "3"])
            command.extend(["-c:a", "libmp3lame", "-qscale:a", "3"])
        
        elif format_index == 3:  # WEBM
            command.extend(["-c:v", "libvpx-vp9", "-b:v", "1M"])
            command.extend(["-c:a", "libopus", "-b:a", "128k"])
        
        elif format_index == 4:  # GIF
            command.extend(["-vf", "fps=10,scale=640:-1:flags=lanczos"])
            command.extend(["-c:v", "gif"])
        
        elif format_index == 5:  # PNG
            command.extend(["-c:v", "png", "-compression_level", "6"])
        
        elif format_index == 6:  # JPG
            command.extend(["-qscale:v", "2"])  # 2-31 (ниже = лучше качество)
        
        # Добавляем выходной файл
        command.append("-y")  # Разрешить перезапись
        command.append(output_file)
        
        return command
    
    def update_progress(self, value, text):
        """Обновляет прогресс-бар"""
        self.progress_bar.setValue(value)
        self.progress_bar.setFormat(text)
    
    def update_file_progress(self, current, total):
        """Обновляет информацию о прогрессе файлов"""
        self.file_progress_label.setText(f"Файл {current} из {total}")
    
    def log_message(self, message):
        """Добавляет сообщение в лог"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        # Автопрокрутка к последнему сообщению
        self.log_text.verticalScrollBar().setValue(
            self.log_text.verticalScrollBar().maximum()
        )
    
    def conversion_finished(self, success, message):
        """Обрабатывает завершение конвертации"""
        self.log_message(message)
        
        if success:
            self.log_message("✓ Конвертация завершена успешно!")
            QMessageBox.information(self, "Успех", "Конвертация завершена успешно!")
        else:
            self.log_message("✗ Произошла ошибка при конвертации.")
            QMessageBox.critical(self, "Ошибка", "Произошла ошибка при конвертации.")
        
        self.update_progress(0, "Готово")
        self.file_progress_label.setText("")
        self.update_status()
    
    def closeEvent(self, event):
        """Обрабатывает закрытие приложения"""
        if self.converter_thread and self.converter_thread.isRunning():
            reply = QMessageBox.question(
                self, "Подтверждение", 
                "Конвертация все еще выполняется. Вы уверены, что хотите закрыть приложение?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            
            if reply == QMessageBox.Yes:
                self.converter_thread.stop()
                self.converter_thread.wait()
                event.accept()
            else:
                event.ignore()
        else:
            self.save_settings()
            event.accept()


def main():
    """Основная функция приложения"""
    app = QApplication(sys.argv)
    
    # Настройка стиля приложения
    app.setStyle("Fusion")
    
    # Темная палитра для приложения
    dark_palette = QPalette()
    dark_palette.setColor(QPalette.Window, QColor(30, 30, 30))
    dark_palette.setColor(QPalette.WindowText, Qt.white)
    dark_palette.setColor(QPalette.Base, QColor(25, 25, 25))
    dark_palette.setColor(QPalette.AlternateBase, QColor(30, 30, 30))
    dark_palette.setColor(QPalette.ToolTipBase, QColor(40, 40, 40))
    dark_palette.setColor(QPalette.ToolTipText, Qt.white)
    dark_palette.setColor(QPalette.Text, Qt.white)
    dark_palette.setColor(QPalette.Button, QColor(40, 40, 40))
    dark_palette.setColor(QPalette.ButtonText, Qt.white)
    dark_palette.setColor(QPalette.BrightText, Qt.red)
    dark_palette.setColor(QPalette.Link, QColor(255, 119, 0))
    dark_palette.setColor(QPalette.Highlight, QColor(255, 119, 0))
    dark_palette.setColor(QPalette.HighlightedText, Qt.black)
    app.setPalette(dark_palette)
    
    # Установка иконки приложения
    app.setApplicationName("File Converter - Swiss Knife")
    app.setApplicationVersion("1.0.0")
    
    # Проверка наличия FFmpeg
    if not check_ffmpeg_installed():
        # Показываем мастер установки FFmpeg
        wizard = FFmpegInstallerWizard()
        if wizard.exec_() == QWizard.Accepted:
            # После установки запускаем основное приложение
            window = ConverterApp()
            window.show()
            sys.exit(app.exec_())
        else:
            sys.exit(1)
    else:
        # FFmpeg уже установлен, запускаем основное приложение
        window = ConverterApp()
        window.show()
        sys.exit(app.exec_())


def check_ffmpeg_installed():
    """Проверяет, установлен ли FFmpeg в системе"""
    try:
        result = subprocess.run(["ffmpeg", "-version"], 
                              capture_output=True, 
                              text=True, 
                              timeout=5)
        return result.returncode == 0
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return False


if __name__ == "__main__":
    main()