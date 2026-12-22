import sys
import requests
import json
import os
import re
import uuid
import html
import time
import shutil
from datetime import datetime
from PySide6.QtCore import QObject, QThread, Signal, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import ( QApplication, QMainWindow, QWidget,
    QTextEdit, QLineEdit, QPushButton, QVBoxLayout,QHBoxLayout,
    QLabel, QComboBox, QDialog, QPlainTextEdit, QMessageBox, QFrame,
    QListWidget, QListWidgetItem, QSizePolicy, QInputDialog, QFileDialog
)
OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODELS_URL = "http://localhost:11434/api/tags"
DEFAULT_MODEL_NAME = "qwen2.5-coder:7b"
MODEL_PLACEHOLDER_TEXT = "Scegliere il modello..."
CODE_FONT_FAMILY = "Segoe UI"
BASE_DIR = getattr(
    sys,
    "_MEIPASS",
    os.path.dirname(os.path.abspath(__file__))
)
DATA_DIR = os.path.join(
    os.environ.get(
        "APPDATA",
        os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    ),
    "Paoletta HUB"
)

CHARACTERS_FILE = os.path.join(DATA_DIR, "characters.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
ARCHIVES_DIR = os.path.join(DATA_DIR, "conversations")
IMAGES_DIR = os.path.join(DATA_DIR, "images")
DISTRIBUTED_IMAGES_DIR = os.path.join(BASE_DIR, "images")
DEFAULT_CHARACTER_IMAGE = os.path.join(
    DISTRIBUTED_IMAGES_DIR,
    "default.png"
)
CHARACTERS = {}
SETTINGS = {
    "character": "",
    "model": ""
}


def copy_missing_file(source, destination):
    if os.path.isfile(source) and not os.path.exists(destination):
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        shutil.copy2(source, destination)


def copy_missing_directory(source, destination):
    if not os.path.isdir(source):
        return

    for root, _, filenames in os.walk(source):
        relative_root = os.path.relpath(root, source)
        destination_root = (
            destination
            if relative_root == "."
            else os.path.join(destination, relative_root)
        )
        os.makedirs(destination_root, exist_ok=True)

        for filename in filenames:
            copy_missing_file(
                os.path.join(root, filename),
                os.path.join(destination_root, filename)
            )


def initialize_data_directory():
    os.makedirs(DATA_DIR, exist_ok=True)

    for filename in ("characters.json", "settings.json"):
        copy_missing_file(
            os.path.join(BASE_DIR, filename),
            os.path.join(DATA_DIR, filename)
        )

    for directory_name in (
        "memory",
        "prompts",
        "conversations",
        "images"
    ):
        copy_missing_directory(
            os.path.join(BASE_DIR, directory_name),
            os.path.join(DATA_DIR, directory_name)
        )


initialize_data_directory()


class ChatInput(QPlainTextEdit):
    returnPressed = Signal()

    def keyPressEvent(self, event):
        if (
            event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and not event.modifiers() & Qt.ShiftModifier
        ):
            self.returnPressed.emit()
            event.accept()
            return

        super().keyPressEvent(event)


def load_characters():
    global CHARACTERS
    if not os.path.exists(CHARACTERS_FILE):
        return

    try:
        with open(CHARACTERS_FILE, "r", encoding="utf-8") as file:
            characters = json.load(file)

        if isinstance(characters, dict):
           # CHARACTERS.update(characters)
            for name, data in characters.items():
                CHARACTERS[name] = data
    except Exception as e:
        print(f"Errore caricamento personaggi: {e}")


def save_characters():
    try:
        with open(CHARACTERS_FILE, "w", encoding="utf-8") as file:
            json.dump(
                CHARACTERS,
                file,
                ensure_ascii=False,
                indent=4
            )
        return True
    except Exception as e:
        print(f"Errore salvataggio personaggi: {e}")
        return False


def load_settings():
    global SETTINGS
    if not os.path.exists(SETTINGS_FILE):
        return

    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as file:
            settings = json.load(file)
        if isinstance(settings, dict):
            SETTINGS["character"] = settings.get("character", "")
            SETTINGS["model"] = settings.get("model", "")
    except Exception as e:
        print(f"Errore caricamento impostazioni: {e}")


def save_settings():
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
            json.dump(
                SETTINGS,
                file,
                ensure_ascii=False,
                indent=4
            )
        return True
    except Exception as e:
        print(f"Errore salvataggio impostazioni: {e}")
        return False


load_characters()
load_settings()


class OllamaModelsWorker(QObject):

    result = Signal(list, str)
    error = Signal(str)

    def __init__(self, preferred_model):
        super().__init__()
        self.preferred_model = preferred_model

    def run(self):
        try:
            response = requests.get(OLLAMA_MODELS_URL, timeout=5)
            response.raise_for_status()
            models = response.json().get("models", [])
            model_names = [
                model["name"]
                for model in models
                if model.get("name")
            ]
            self.result.emit(model_names, self.preferred_model)
        except Exception as e:
            self.error.emit(str(e))


class OllamaWorker(QObject):

    finished = Signal(str)
    error = Signal(str)
    cancelled = Signal()
    chunk = Signal(str)

    def __init__(self, messages, model_name):
        super().__init__()
        self.messages = messages
        self.model_name = model_name
        self._cancel_requested = False
        self.session = requests.Session()

    def cancel(self):
        self._cancel_requested = True
        self.session.close()

    def run(self):

        try:
            response = self.session.post(
                OLLAMA_URL,
                json={
                    "model": self.model_name,
                    "messages": self.messages,
                    "stream": True
                },
                stream=True,
                timeout=300
            )

            if self._cancel_requested:
                self.cancelled.emit()
                return

            response.raise_for_status()

            answer_parts = []

            for line in response.iter_lines(decode_unicode=True):
                if self._cancel_requested:
                    response.close()
                    self.cancelled.emit()
                    return

                if not line:
                    continue

                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue

                content = data.get("message", {}).get("content", "")
                if content:
                    answer_parts.append(content)
                    self.chunk.emit(content)

            if self._cancel_requested:
                self.cancelled.emit()
                return

            answer = "".join(answer_parts)
            self.finished.emit(answer)

        except Exception as e:
            if self._cancel_requested:
                self.cancelled.emit()
            else:
                self.error.emit(str(e))
            
# -------------------- FINESTRA EDITOR PERSONALITA' -------------------------
class PromptEditorDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)

        character_name = parent.character_name if parent else ""
        prompt_file = parent.get_prompt_file_for_read() if parent else ""
        self.setWindowTitle(
            f"Paoletta HUB - AI Locale. Personalità di {character_name}"
        )

        self.resize(700, 500)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Caratteristica del personaggio"))
        self.title_editor = QLineEdit()
        self.title_editor.setText(
            parent.get_character_title() if parent else ""
        )
        self.title_editor.setPlaceholderText(
            "Esempio: Assistente Python"
        )
        layout.addWidget(self.title_editor)

        self.editor = QPlainTextEdit()

        try:

            with open(
                prompt_file,
                "r",
                encoding="utf-8"
            ) as file:

                self.editor.setPlainText(
                    file.read()
                )

        except Exception:
            pass
        info_label = QLabel(
            f"Modifica il comportamento e la personalità di {character_name}."
        )
        info_label.setStyleSheet("font-size: 16px; font-family: 'Michroma'; font-Weight: bold")
        info_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(info_label)
        layout.addWidget(self.editor)
        buttons = QHBoxLayout()

        btn_save = QPushButton("Salva")
        btn_cancel = QPushButton("Annulla")

        btn_save.clicked.connect(self.save_prompt)
        btn_cancel.clicked.connect(self.reject)

        buttons.addStretch()
        buttons.addWidget(btn_save)
        buttons.addWidget(btn_cancel)
        
        layout.addLayout(buttons)

    def save_prompt(self):

        try:

            if self.parent():
                title = self.title_editor.text().strip()
                CHARACTERS[self.parent().character_name]["title"] = title
                save_characters()

            with open(
                self.parent().get_prompt_file(),
                "w",
                encoding="utf-8"
            ) as file:

                file.write(
                    self.editor.toPlainText()
                )

            self.accept()

        except Exception as e:

            print(e)


class AddCharacterDialog(QDialog):

    def __init__(self, parent=None, character_name=""):
        super().__init__(parent)

        self.character_name = character_name
        self.setWindowTitle(
            "Paoletta HUB - AI Locale. Modifica personaggio" if character_name else "Paoletta HUB - AI Locale.Nuovo personaggio"
        )
        self.resize(700, 500)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Nome del personaggio"))
        self.name_editor = QLineEdit()
        self.name_editor.setPlaceholderText("Esempio: Lorena")
        if character_name:
            self.name_editor.setText(character_name)
            self.name_editor.setReadOnly(True)
        layout.addWidget(self.name_editor)

        layout.addWidget(QLabel("Caratteristica del personaggio"))
        self.title_editor = QLineEdit()
        self.title_editor.setPlaceholderText(
            "Esempio: Assistente Python"
        )
        if character_name and parent:
            self.title_editor.setText(parent.get_character_title())
        layout.addWidget(self.title_editor)

        layout.addWidget(QLabel("Descrizione della personalità"))
        self.prompt_editor = QPlainTextEdit()
        self.prompt_editor.setPlaceholderText(
            "Descrivi tono, stile, interessi e comportamento del personaggio."
        )
        if character_name:
            try:
                prompt_file = parent.get_prompt_file_for_read()
                with open(prompt_file, "r", encoding="utf-8") as file:
                    self.prompt_editor.setPlainText(file.read())
            except Exception:
                pass
        else:
            self.prompt_editor.setPlainText(
                "Mantieni un tono cordiale e professionale.\n\n"
                "Rispondi sempre in italiano salvo richiesta diversa.\n\n"
                "La cronologia completa della conversazione ti viene sempre fornita.\n\n"
                "Prima di rispondere analizza i messaggi precedenti e utilizza "
                "le informazioni già conosciute senza affermare di non poterle ricordare."
            )
        layout.addWidget(self.prompt_editor)

        layout.addWidget(QLabel("Immagine del personaggio"))
        image_row = QHBoxLayout()
        self.image_path_editor = QLineEdit()
        self.image_path_editor.setReadOnly(True)
        self.selected_image_path = ""

        if character_name and parent:
            existing_image = parent.get_character_image_file()
            if existing_image:
                self.image_path_editor.setText(existing_image)
                self.selected_image_path = existing_image

        btn_choose_image = QPushButton("Scegli immagine locale")
        btn_choose_image.clicked.connect(self.choose_image)
        image_row.addWidget(self.image_path_editor)
        image_row.addWidget(btn_choose_image)
        layout.addLayout(image_row)

        buttons = QHBoxLayout()

        btn_save = QPushButton(
            "Salva" if character_name else "Crea"
        )
        btn_cancel = QPushButton("Annulla")

        btn_save.clicked.connect(self.accept)
        btn_cancel.clicked.connect(self.reject)

        buttons.addStretch()
        buttons.addWidget(btn_save)
        buttons.addWidget(btn_cancel)
        layout.addLayout(buttons)

    def choose_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Scegli immagine del personaggio",
            "",
            "Immagini (*.png *.jpg *.jpeg *.webp *.bmp);;Tutti i file (*.*)"
        )
        if not file_path:
            return

        extension = os.path.splitext(file_path)[1].lower()
        if extension not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            QMessageBox.warning(
                self,
                "Formato non valido",
                "Seleziona un'immagine PNG, JPG, JPEG, WEBP o BMP."
            )
            return

        self.selected_image_path = file_path
        self.image_path_editor.setText(file_path)


class ConversationsDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Paoletta HUB - AI Locale --- discussioni archiviate di " + (parent.character_name + " ---" if parent else ""))
        self.resize(700, 500)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Seleziona una discussione"))

        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget)

        buttons = QHBoxLayout()
        self.btn_open = QPushButton("Apri")
        self.btn_rename = QPushButton("Rinomina")
        self.btn_delete = QPushButton("Elimina")
        btn_close = QPushButton("Chiudi")

        self.btn_open.clicked.connect(self.accept)
        self.btn_rename.clicked.connect(self.rename_selected)
        self.btn_delete.clicked.connect(self.delete_selected)
        btn_close.clicked.connect(self.reject)

        buttons.addWidget(self.btn_rename)
        buttons.addWidget(self.btn_delete)
        buttons.addStretch()
        buttons.addWidget(self.btn_open)
        buttons.addWidget(btn_close)
        layout.addLayout(buttons)

        self.load_conversations(parent)

    def load_conversations(self, parent):
        self.list_widget.clear()
        for conversation in parent.list_archived_conversations():
            item = QListWidgetItem(conversation["title"])
            item.setData(Qt.UserRole, conversation["id"])
            item.setToolTip(
                f"{conversation['character']} - "
                f"{conversation['updated_at']} - "
                f"{conversation['model']}"
            )
            self.list_widget.addItem(item)

        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)
        self.btn_open.setEnabled(self.list_widget.count() > 0)
        self.btn_rename.setEnabled(self.list_widget.count() > 0)
        self.btn_delete.setEnabled(self.list_widget.count() > 0)

    def rename_selected(self):
        item = self.list_widget.currentItem()
        if item is None:
            return

        conversation_id = item.data(Qt.UserRole)
        current_title = item.text()
        new_title, accepted = QInputDialog.getText(
            self,
            "Rinomina discussione",
            "Nuovo titolo:",
            text=current_title
        )
        new_title = new_title.strip()
        if not accepted or not new_title:
            return

        if self.parent().rename_archived_conversation(
            conversation_id,
            new_title[:100]
        ):
            self.load_conversations(self.parent())

    def delete_selected(self):
        item = self.list_widget.currentItem()
        if item is None:
            return

        conversation_id = item.data(Qt.UserRole)
        result = QMessageBox.question(
            self,
            "Elimina discussione",
            "Vuoi eliminare definitivamente questa discussione?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if result == QMessageBox.Yes:
            self.parent().delete_archived_conversation(conversation_id)
            self.load_conversations(self.parent())

    def selected_conversation_id(self):
        item = self.list_widget.currentItem()
        if item is None:
            return ""
        return item.data(Qt.UserRole)


class MainWindow(QMainWindow):

    MAX_MESSAGES = 30

    def __init__(self):
        super().__init__()

        app_icon_path = os.path.join(
            DISTRIBUTED_IMAGES_DIR,
            "icona.ico"
        )
        self.app_icon = QIcon(app_icon_path)
        if not self.app_icon.isNull():
            self.setWindowIcon(self.app_icon)
        self.thread = None
        self.worker = None
        self.models_thread = None
        self.models_worker = None
        self.active_conversation_id = ""
        self.typing_dot_count = 0
        self.typing_line_count = 0
        self.typing_completed_cycles = 0
        self.typing_started_at = None
        self.typing_line_started_at = None
        self.typing_completed_seconds = 0.0
        self.first_response_received = False
        self.streaming_text = ""
        self.streaming_started = False
        self.typing_timer = QTimer(self)
        self.typing_timer.setInterval(420)
        self.typing_timer.timeout.connect(self.update_typing_indicator)

        self.resize(1400, 800)  # ------------- Dimensione finestra iniziale -----------------

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)

        # ==================================================
        # SIDEBAR
        # ==================================================

        sidebar_widget = QWidget()
        sidebar_widget.setFixedWidth(260)
        sidebar = QVBoxLayout(sidebar_widget)
        sidebar.setContentsMargins(11, 11, 11, 20)

        self.cmb_character = QComboBox()
        for character_name in CHARACTERS:
            self.cmb_character.addItem(
                self.format_character_combo_label(character_name),
                character_name
            )
        self.cmb_character.setPlaceholderText("Seleziona personaggio")
        self.cmb_character.setCurrentIndex(-1)
        self.character_name = ""
        self.system_prompt = ""
        self.active_conversation_id = uuid.uuid4().hex
        self.messages = []
        os.makedirs(ARCHIVES_DIR, exist_ok=True)

        self.info_label = QLabel("AI Locale")
        self.info_label.setAlignment(Qt.AlignCenter)
        self.info_label.setStyleSheet("font-family:'Michroma'; font-size:18pt;")
        sidebar.addWidget(self.info_label)

        self.sidebar_character_title = QLabel(self.get_character_title())
        self.sidebar_character_title.setAlignment(Qt.AlignCenter)
        self.sidebar_character_title.setWordWrap(True)
        self.sidebar_character_title.setStyleSheet(
            "font-family:'Michroma';"
            "font-size:10pt;"
            "color:#cfcfcf;"
        )
        sidebar.addWidget(self.sidebar_character_title)

        self.sidebar_character_avatar = QLabel()
        self.sidebar_character_avatar.setFixedSize(96, 96)
        self.sidebar_character_avatar.setAlignment(Qt.AlignCenter)
        self.sidebar_character_avatar.setScaledContents(False)
        self.sidebar_character_avatar.setStyleSheet(           
            "background-color: #101010;"
            "border: 1px solid #303030;"
            "border-radius: 48px;"
        )
        sidebar.addWidget(
            self.sidebar_character_avatar,
            alignment=Qt.AlignCenter
        )

        sidebar.addWidget(QLabel("Modello LLM"))

        self.cmb_model = QComboBox()
        self.cmb_model.setMaximumWidth(240)
        self.cmb_model.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        self.cmb_model.setMinimumContentsLength(18)
        sidebar.addWidget(self.cmb_model)

        self.btn_refresh_models = QPushButton("Aggiorna modelli")
        self.btn_refresh_models.setToolTip("Rileva e aggiorna la lista dei modelli disponibili\n"
                                           "(in caso di aggiunta o rimozione dei modelli Ollama).")
        self.btn_refresh_models.clicked.connect(self.refresh_models)
        sidebar.addWidget(self.btn_refresh_models)
        self.refresh_models()
        self.cmb_model.currentTextChanged.connect(self.save_selected_model)

        sidebar.addSpacing(10)

        sidebar.addWidget(QLabel("Personaggio"))
        self.cmb_character.currentIndexChanged.connect(
            lambda index: self.change_character(
                self.cmb_character.itemData(index) if index >= 0 else ""
            )
        )
        sidebar.addWidget(self.cmb_character)

        sidebar.addSpacing(10)

        self.btn_new_chat = QPushButton("Nuova Chat")
        self.btn_new_chat.clicked.connect(self.new_chat)
        sidebar.addWidget(self.btn_new_chat)

        self.btn_archive = QPushButton("Archivio Discussioni")
        self.btn_archive.clicked.connect(self.open_conversations_dialog)
        sidebar.addWidget(self.btn_archive)

        self.btn_prompt = QPushButton("Aggiorna Personalità")
        self.btn_prompt.clicked.connect(
            self.edit_prompt
        )
        sidebar.addWidget(self.btn_prompt)

        sidebar.addSpacing(15)

        self.btn_add_character = QPushButton("Nuovo Personaggio")
        self.btn_add_character.clicked.connect(self.add_character)
        sidebar.addWidget(self.btn_add_character)

        self.btn_edit_character = QPushButton("Modifica Personaggio")
        self.btn_edit_character.clicked.connect(self.edit_character)
        sidebar.addWidget(self.btn_edit_character)

        self.btn_delete_character = QPushButton("Elimina Personaggio")
        self.btn_delete_character.clicked.connect(self.delete_character)
        sidebar.addWidget(self.btn_delete_character)

        sidebar.addSpacing(15)

        self.lbl_status = QLabel("Risposta Pronta")
        sidebar.addWidget(self.lbl_status)

        self.lbl_typing_elapsed = QLabel("Tempo Risposta in: 0 s")
        sidebar.addWidget(self.lbl_typing_elapsed)

        self.lbl_messages = QLabel()
        sidebar.addWidget(self.lbl_messages)

        sidebar.addStretch()
        self.miologo_image = QLabel()
        self.miologo_image.setFixedSize(180, 180)
        
        self.miologo_image.setAlignment(
            Qt.AlignBottom | Qt.AlignHCenter
        )
        self.miologo_image.setScaledContents(False)
        logo_pixmap = QPixmap(
            os.path.join(DISTRIBUTED_IMAGES_DIR, "miologo.png")
        )
        if not logo_pixmap.isNull():
            self.miologo_image.setPixmap(
                logo_pixmap.scaled(
                    180,
                    180,
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation
                )
            )
        sidebar.addWidget(
            self.miologo_image,
            alignment = Qt.AlignCenter
        )

        # ==================================================
        # CHAT
        # ==================================================

        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        self.chat.setStyleSheet(
            "QTextEdit {"
            " background-color: #17191c;"
            " color: #e8e8e8;"
            " font-size: 14px;"
            " border: none;"
            "}"
        )
        chat_container = QFrame()
        chat_container.setStyleSheet(
            "QFrame {"
            " background-color: #17191c;"
            " border: 2px solid #111D2D;"
            " border-radius: 8px;"
            "}"
        )
        chat_container_layout = QVBoxLayout(chat_container)
        chat_container_layout.setContentsMargins(1, 1, 1, 1)
        chat_container_layout.addWidget(self.chat)

        self.input = ChatInput()
        self.input.setPlaceholderText( "Scrivi un messaggio..." )
        self.input.setFixedHeight(
            self.input.fontMetrics().lineSpacing() * 3 + 10
        )
        # Input soprastante
        self.input.setStyleSheet(
            "QPlainTextEdit {"
            " background-color: #17191C;"
            
            "}"
        )

        self.input.returnPressed.connect( self.send_message )

        input_container = QFrame() # QFrame sottostante per l'input  #053FC4 #111D2D
        input_container.setStyleSheet(
            "QFrame {"
            " background-color: #17191C;"
            " border: 2px solid #393939;"
            " border-radius: 24px;"
            "}"
        )
        input_layout = QVBoxLayout(input_container)
        input_layout.setContentsMargins(6, 6, 6, 6)
        input_layout.setSpacing(0)
        input_layout.addWidget(self.input)
        input_container.setFixedHeight(self.input.height() + 15 )        

        self.btn_send = QPushButton( "Invia ▶" )

        self.btn_send.clicked.connect( self.send_message )

        self.btn_cancel = QPushButton("Stop 🔲")
        self.btn_cancel.clicked.connect(self.cancel_request)
        self.btn_cancel.setEnabled(False)

        buttons_column = QVBoxLayout()
        buttons_column.setContentsMargins(0, 0, 0, 0)
        buttons_column.addWidget(self.btn_send)
        buttons_column.addWidget(self.btn_cancel)

        bottom = QHBoxLayout()
        bottom.addWidget(input_container)
        bottom.addLayout(buttons_column)

        chat_layout = QVBoxLayout()
        chat_layout.addWidget(chat_container)
        chat_layout.addLayout(bottom)   

        # ==================================================
        # COLONNA PERSONAGGIO
        # ==================================================

        self.character_image = QLabel()
        self.character_image.setMinimumWidth(300)
        self.character_image.setMinimumHeight(300)
        self.character_image.setSizePolicy(
            QSizePolicy.Expanding,
            QSizePolicy.Expanding
        )
        self.character_image.setAlignment(Qt.AlignCenter)
        self.character_image.setScaledContents(False)
        self.character_image.setStyleSheet(
            "background-color: #101010;"
        )
        self.load_character_image()

        self.character_name_image_label = QLabel(
            self.format_character_name_label()
        )
        self.character_name_image_label.setAlignment(Qt.AlignCenter)
        self.character_name_image_label.setFixedHeight(44)
        self.character_name_image_label.setStyleSheet( "font-family: 'Michroma';" "font-size: 24px;""font-weight: bold;")

        self.toggle_character_image_button = QPushButton(
            "Nascondi immagine personaggio"
        )
        self.toggle_character_image_button.clicked.connect(
            self.toggle_character_image
        )
        self.toggle_character_image_button.setFixedWidth(220)
        self.update_character_image_button()

        character_column_layout = QVBoxLayout()
        character_column_layout.setContentsMargins(0, 0, 0, 0)
        character_column_layout.setSpacing(6)
        character_column_layout.addWidget(self.character_name_image_label)
        character_column_layout.addWidget(self.character_image)
        character_column_layout.addWidget(
            self.toggle_character_image_button,
            alignment=Qt.AlignCenter
        )

        character_column_widget = QWidget()
        character_column_widget.setLayout(character_column_layout)

        # ==================================================
        # LAYOUT FINALE
        # ==================================================

        main_layout.addWidget(sidebar_widget)
        main_layout.addLayout(chat_layout)
        main_layout.addWidget(character_column_widget)
        main_layout.setStretch(0, 0)
        main_layout.setStretch(1, 2)
        main_layout.setStretch(2, 2)

        self.setWindowTitle(
            "Paoletta HUB - AI Locale"
            if not self.character_name
            else f"Paoletta HUB - AI Locale. Personalità di {self.character_name}"
        )
        self.render_chat()

        self.update_message_counter()

    def refresh_models(self):

        previous_model = self.cmb_model.currentText()
        character_model = self.get_character_model()
        preferred_model = (
            character_model
            or previous_model
            or SETTINGS["model"]
        )

        self.models_thread = QThread()
        self.models_worker = OllamaModelsWorker(preferred_model)
        self.models_worker.moveToThread(self.models_thread)
        self.models_thread.started.connect(self.models_worker.run)
        self.models_worker.result.connect(self.apply_loaded_models)
        self.models_worker.error.connect(self.apply_loaded_models_error)
        self.models_worker.result.connect(self.models_thread.quit)
        self.models_worker.error.connect(self.models_thread.quit)
        self.models_thread.finished.connect(self.models_worker.deleteLater)
        self.models_thread.finished.connect(self.models_thread.deleteLater)
        self.models_thread.start()

    def apply_loaded_models(self, model_names, preferred_model):
        model_names = list(model_names)

        self.cmb_model.clear()

        if preferred_model and preferred_model in model_names:
            self.cmb_model.addItems(model_names)
            self.cmb_model.setCurrentText(preferred_model)
        elif not preferred_model and DEFAULT_MODEL_NAME in model_names:
            self.cmb_model.addItems(model_names)
            self.cmb_model.setCurrentText(DEFAULT_MODEL_NAME)
        elif model_names:
            self.cmb_model.addItem(MODEL_PLACEHOLDER_TEXT)
            self.cmb_model.addItems(model_names)
            self.cmb_model.setCurrentText(MODEL_PLACEHOLDER_TEXT)
        else:
            self.cmb_model.addItem(MODEL_PLACEHOLDER_TEXT)
            self.cmb_model.setCurrentText(MODEL_PLACEHOLDER_TEXT)

    def apply_loaded_models_error(self, error_message):
        current_model = self.cmb_model.currentText()
        if current_model == MODEL_PLACEHOLDER_TEXT:
            current_model = ""

        preferred_model = (
            self.get_character_model()
            or current_model
            or SETTINGS["model"]
            or DEFAULT_MODEL_NAME
        )
        self.apply_loaded_models([preferred_model], preferred_model)
        print(f"Errore caricamento modelli Ollama: {error_message}")

    def save_selected_model(self, model_name):
        if model_name == MODEL_PLACEHOLDER_TEXT:
            SETTINGS["model"] = ""
            save_settings()
            if self.character_name:
                CHARACTERS.setdefault(self.character_name, {}).pop(
                    "default_model",
                    None
                )
                save_characters()
            return

        if not model_name:
            return
        SETTINGS["model"] = model_name
        save_settings()
        if self.character_name:
            CHARACTERS.setdefault(self.character_name, {})["default_model"] = model_name
            save_characters()

    def load_character_image(self):
        if not hasattr(self, "character_name"):
            return

        if not self.character_name:
            image_path = self.get_default_character_image()
            self.character_pixmap = QPixmap(image_path) if image_path else QPixmap()
            self.refresh_character_image()
            QTimer.singleShot(0, self.refresh_character_image)
            if hasattr(self, "toggle_character_image_button"):
                self.toggle_character_image_button.setEnabled(False)
                self.toggle_character_image_button.setText(
                    "Immagine predefinita"
                )
            return

        config = CHARACTERS.get(self.character_name, {})
        if config.get("hide_image", False):
            image_path = self.get_default_character_image()
        else:
            image_path = self.get_character_image_file()

        self.character_pixmap = QPixmap(image_path) if image_path else QPixmap()
        self.refresh_character_image()
        QTimer.singleShot(0, self.refresh_character_image)

        if hasattr(self, "toggle_character_image_button"):
            self.update_character_image_button()

    def toggle_character_image(self):
        if not self.character_name:
            return
        config = CHARACTERS.setdefault(self.character_name, {})
        config["hide_image"] = not bool(config.get("hide_image", False))
        save_characters()
        self.load_character_image()

    def update_character_image_button(self):
        if not self.character_name:
            self.toggle_character_image_button.setEnabled(False)
            self.toggle_character_image_button.setText(
                "Immagine predefinita"
            )
            return

        self.toggle_character_image_button.setEnabled(True)
        hidden = bool(
            CHARACTERS.get(self.character_name, {}).get("hide_image", False)
        )
        self.toggle_character_image_button.setText(
            "Mostra immagine personaggio" if hidden
            else "Nascondi immagine personaggio"
        )

    def refresh_character_image(self):
        if not hasattr(self, "character_image"):
            return

        if not hasattr(self, "character_pixmap") or self.character_pixmap.isNull():
            self.character_image.clear()
            self.character_image.setText("Immagine non disponibile")
            if hasattr(self, "sidebar_character_avatar"):
                self.sidebar_character_avatar.clear()
            return

        scaled = self.character_pixmap.scaled(
            self.character_image.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )
        self.character_image.setPixmap(scaled)

        if hasattr(self, "sidebar_character_avatar"):
            sidebar_scaled = self.character_pixmap.scaled(
                96,
                96,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
            self.sidebar_character_avatar.setPixmap(sidebar_scaled)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "character_image"):
            self.refresh_character_image()

    # ======================================================
    # MEMORIA
    # ======================================================

    def get_character_file(self, file_type):

        relative_path = CHARACTERS[self.character_name][file_type]
        return os.path.join(DATA_DIR, relative_path)

    def get_character_file_for_read(self, file_type):
        data_file = self.get_character_file(file_type)
        if os.path.isfile(data_file):
            return data_file

        relative_path = CHARACTERS[self.character_name][file_type]
        distributed_file = os.path.join(BASE_DIR, relative_path)
        if os.path.isfile(distributed_file):
            return distributed_file

        return data_file

    def get_character_image_file(self):
        config = CHARACTERS.get(self.character_name, {})
        relative_path = str(config.get("image", "")).strip()
        if relative_path:
            image_file = os.path.join(DATA_DIR, relative_path)
            if os.path.isfile(image_file):
                return image_file
            distributed_image_file = os.path.join(BASE_DIR, relative_path)
            if os.path.isfile(distributed_image_file):
                return distributed_image_file

        character_slug = str(config.get("slug", "")).strip()
        if not character_slug:
            character_slug = re.sub(
                r"[^a-z0-9]+",
                "_",
                self.character_name.lower()
            ).strip("_")

        for extension in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            for image_directory in (
                IMAGES_DIR,
                DISTRIBUTED_IMAGES_DIR
            ):
                candidate = os.path.join(
                    image_directory,
                    f"{character_slug}{extension}"
                )
                if os.path.isfile(candidate):
                    return candidate
        return ""

    def get_default_character_image(self):
        if os.path.isfile(DEFAULT_CHARACTER_IMAGE):
            return DEFAULT_CHARACTER_IMAGE
        for extension in (".jpg", ".jpeg", ".webp", ".bmp"):
            candidate = os.path.join(
                DISTRIBUTED_IMAGES_DIR,
                f"default{extension}"
            )
            if os.path.isfile(candidate):
                return candidate
        return ""

    def copy_character_image(self, character_slug, source_path):
        if not source_path or not os.path.isfile(source_path):
            return ""

        extension = os.path.splitext(source_path)[1].lower()
        if extension not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            raise ValueError("Formato immagine non supportato.")

        os.makedirs(IMAGES_DIR, exist_ok=True)
        destination = os.path.join(IMAGES_DIR, f"{character_slug}{extension}")

        if os.path.abspath(source_path) != os.path.abspath(destination):
            shutil.copy2(source_path, destination)

        for candidate_extension in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            old_image = os.path.join(IMAGES_DIR, f"{character_slug}{candidate_extension}")
            if (
                os.path.isfile(old_image)
                and os.path.abspath(old_image) != os.path.abspath(destination)
            ):
                os.remove(old_image)

        return os.path.join("images", os.path.basename(destination)).replace("\\", "/")

    def get_character_title(self):
        config = CHARACTERS.get(self.character_name, {})
        return str(config.get("title", "")).strip()

    def format_character_combo_label(self, character_name):
        title = str(
            CHARACTERS.get(character_name, {}).get("title", "")
        ).strip()
        return f"{character_name} ({title})" if title else character_name

    def get_character_model(self):
        config = CHARACTERS.get(self.character_name, {})
        return str(config.get("default_model", "")).strip()

    def format_character_name_label(self):
        if not self.character_name:
            return (
                '<span style="font-family:Michroma;font-size:24px;'
                'font-weight:bold;">AI Locale</span>'
            )
        title = self.get_character_title()
        name = html.escape(self.character_name.upper())
        if not title:
            return (
                f'<span style="font-family:Michroma;font-size:24px;'
                f'font-weight:bold;">{name}</span>'
            )
        escaped_title = html.escape(title)
        return (
            f'<span style="font-family:Michroma;font-size:24px;'
            f'font-weight:bold;">{name}</span>'
            f'<span style="font-family:Michroma;font-size:14px;">'
            f' - {escaped_title}</span>'
        )

    def update_character_name_label(self):
        if hasattr(self, "character_name_image_label"):
            self.character_name_image_label.setText(
                self.format_character_name_label()
            )
        if hasattr(self, "sidebar_character_title"):
            self.sidebar_character_title.setText(
                self.get_character_title()
            )

    def get_memory_file(self):

        return self.get_character_file("memory")

    def get_prompt_file(self):

        return self.get_character_file("prompt")

    def get_prompt_file_for_read(self):

        return self.get_character_file_for_read("prompt")

    def get_memory_file_for_read(self):

        return self.get_character_file_for_read("memory")

    def read_character_prompt(self):

        try:
            with open(
                self.get_prompt_file_for_read(),
                "r",
                encoding="utf-8"
            ) as file:
                return file.read()
        except Exception:
            return ""

    def load_memory(self):

        self.system_prompt = self.read_character_prompt()

        try:
            with open(
                self.get_memory_file_for_read(),
                "r",
                encoding="utf-8"
            ) as file:

                self.messages = json.load(file)

        except Exception:

            self.messages = [
                {
                    "role": "system",
                    "content": self.system_prompt
                }
            ]

        if not isinstance(self.messages, list):
            self.messages = []

        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0]["content"] = self.system_prompt
        else:
            self.messages.insert(
                0,
                {
                    "role": "system",
                    "content": self.system_prompt
                }
            )

    def save_memory(self):

        if not getattr(self, "character_name", ""):
            return

        try:
            os.makedirs(
                os.path.dirname(self.get_memory_file()),
                exist_ok=True
            )
            with open(
                self.get_memory_file(),
                "w",
                encoding="utf-8"
            ) as file:

                json.dump(
                    self.messages,
                    file,
                    ensure_ascii=False,
                    indent=4
                )
            self.archive_current_conversation()

        except Exception as e:

            print( f"Errore salvataggio: {e}" )

    def conversation_title(self):
        for message in self.messages:
            if message.get("role") == "user":
                title = message.get("content", "").strip().replace("\n", " ")
                if title:
                    return title[:60]
        return f"Discussione con {self.character_name}"

    def archive_current_conversation(self):
        if not getattr(self, "character_name", ""):
            return
        if not any(
            message.get("role") in ("user", "assistant")
            for message in getattr(self, "messages", [])
        ):
            return
        if not hasattr(self, "cmb_model"):
            return

        if not getattr(self, "active_conversation_id", ""):
            self.active_conversation_id = uuid.uuid4().hex

        matching_files = []
        if os.path.isdir(ARCHIVES_DIR):
            for filename in os.listdir(ARCHIVES_DIR):
                if not filename.endswith(".json"):
                    continue
                candidate_file = os.path.join(ARCHIVES_DIR, filename)
                try:
                    with open(candidate_file, "r", encoding="utf-8") as file:
                        candidate = json.load(file)
                    if (
                        candidate.get("character") == self.character_name
                        and candidate.get("messages") == self.messages
                    ):
                        matching_files.append((candidate_file, candidate))
                except Exception:
                    continue

        if matching_files:
            matching_files.sort(
                key=lambda item: item[1].get("created_at", "")
            )
            archive_file, existing = matching_files[0]
            matched_id = os.path.basename(archive_file)[:-5]
            self.active_conversation_id = matched_id
            for duplicate_file, _ in matching_files[1:]:
                if os.path.abspath(duplicate_file) != os.path.abspath(archive_file):
                    try:
                        os.remove(duplicate_file)
                    except Exception:
                        pass
        else:
            archive_file = os.path.join(
                ARCHIVES_DIR,
                f"{self.active_conversation_id}.json"
            )
            existing = {}

        os.makedirs(ARCHIVES_DIR, exist_ok=True)
        if os.path.exists(archive_file):
            try:
                with open(archive_file, "r", encoding="utf-8") as file:
                    existing = json.load(file)
            except Exception:
                existing = {}

        now = datetime.now().isoformat(timespec="seconds")
        archive = {
            "id": self.active_conversation_id,
            "title": existing.get("title") or self.conversation_title(),
            "character": self.character_name,
            "model": self.cmb_model.currentText(),
            "created_at": existing.get("created_at") or now,
            "updated_at": now,
            "messages": self.messages
        }

        with open(archive_file, "w", encoding="utf-8") as file:
            json.dump(
                archive,
                file,
                ensure_ascii=False,
                indent=4
            )

    def list_archived_conversations(self):
        conversations = []
        if not os.path.isdir(ARCHIVES_DIR):
            return conversations

        for filename in os.listdir(ARCHIVES_DIR):
            if not filename.endswith(".json"):
                continue
            archive_file = os.path.join(ARCHIVES_DIR, filename)
            try:
                with open(archive_file, "r", encoding="utf-8") as file:
                    conversation = json.load(file)
                if conversation.get("character") == self.character_name:
                    conversation["id"] = conversation.get("id") or filename[:-5]
                    conversation["_archive_file"] = archive_file
                    conversations.append(conversation)
            except Exception as e:
                print(f"Errore lettura archivio: {e}")

        conversations.sort(
            key=lambda item: item.get("updated_at", ""),
            reverse=True
        )

        deduplicated = []
        seen = set()
        for conversation in conversations:
            key = (
                conversation.get("character"),
                json.dumps(
                    conversation.get("messages", []),
                    ensure_ascii=False,
                    sort_keys=True
                )
            )
            if key in seen:
                duplicate_file = conversation.get("_archive_file")
                if duplicate_file:
                    try:
                        os.remove(duplicate_file)
                    except Exception:
                        pass
                continue
            seen.add(key)
            conversation.pop("_archive_file", None)
            deduplicated.append(conversation)

        return deduplicated

    def open_conversations_dialog(self):
        dialog = ConversationsDialog(self)
        if dialog.exec() != QDialog.Accepted:
            return

        conversation_id = dialog.selected_conversation_id()
        if conversation_id:
            self.open_archived_conversation(conversation_id)

    def open_archived_conversation(self, conversation_id):
        archive_file = os.path.join(ARCHIVES_DIR, f"{conversation_id}.json")
        if not os.path.exists(archive_file):
            return

        try:
            self.save_memory()
            with open(archive_file, "r", encoding="utf-8") as file:
                conversation = json.load(file)
            self.messages = conversation.get("messages", [])
            self.active_conversation_id = conversation_id
            if not self.messages or self.messages[0].get("role") != "system":
                self.messages.insert(
                    0,
                    {
                        "role": "system",
                        "content": self.system_prompt
                    }
                )
            self.save_memory()
            self.render_chat()
            self.update_message_counter()
        except Exception as e:
            QMessageBox.critical(
                self,
                "Errore",
                f"Impossibile aprire la discussione:\n{e}"
            )

    def rename_archived_conversation(self, conversation_id, new_title):
        archive_file = os.path.join(ARCHIVES_DIR, f"{conversation_id}.json")
        try:
            with open(archive_file, "r", encoding="utf-8") as file:
                conversation = json.load(file)

            conversation["title"] = new_title
            conversation["updated_at"] = datetime.now().isoformat(
                timespec="seconds"
            )

            with open(archive_file, "w", encoding="utf-8") as file:
                json.dump(
                    conversation,
                    file,
                    ensure_ascii=False,
                    indent=4
                )
            return True
        except Exception as e:
            QMessageBox.critical(
                self,
                "Errore",
                f"Impossibile rinominare la discussione:\n{e}"
            )
            return False

    def delete_archived_conversation(self, conversation_id):
        archive_file = os.path.join(ARCHIVES_DIR, f"{conversation_id}.json")
        try:
            if os.path.exists(archive_file):
                os.remove(archive_file)
            if conversation_id == self.active_conversation_id:
                self.active_conversation_id = ""
                self.messages = [
                    {
                        "role": "system",
                        "content": self.system_prompt
                    }
                ]
                self.new_chat()
        except Exception as e:
            QMessageBox.critical(
                self,
                "Errore",
                f"Impossibile eliminare la discussione:\n{e}"
            )

    # ======================================================
    # UTILITA'
    # ======================================================
    def edit_prompt(self):

        if not self.character_name:
            QMessageBox.warning(
                self,
                "Personaggio mancante",
                "Seleziona un personaggio prima di modificare la personalità."
            )
            return

        dialog = PromptEditorDialog(self)

        if dialog.exec():

            self.reload_prompt()

            self.chat.append(
                "<b style='color:#77c98b;'>Sistema:</b> Personalità aggiornata."
            )

    def add_character(self):

        dialog = AddCharacterDialog(self)

        if not dialog.exec():
            return

        character_name = dialog.name_editor.text().strip()
        character_title = dialog.title_editor.text().strip()
        custom_prompt = dialog.prompt_editor.toPlainText().strip()

        if not character_name:
            QMessageBox.warning(
                self,
                "Nome mancante",
                "Inserisci un nome per il personaggio."
            )
            return

        if any(
            existing_name.lower() == character_name.lower()
            for existing_name in CHARACTERS
        ):
            QMessageBox.warning(
                self,
                "Personaggio esistente",
                "Esiste già un personaggio con questo nome."
            )
            return

        slug = re.sub(
            r"[^a-zA-Z0-9]+",
            "_",
            character_name.lower(),
            flags=re.ASCII
        ).strip("_")

        if not slug:
            QMessageBox.warning(
                self,
                "Nome non valido",
                "Il nome deve contenere almeno una lettera o un numero."
            )
            return

        existing_slugs = {
            config["slug"]
            for config in CHARACTERS.values()
        }
        original_slug = slug
        suffix = 2
        while slug in existing_slugs:
            slug = f"{original_slug}_{suffix}"
            suffix += 1

        memory_relative = f"memory/{slug}_memory.json"
        prompt_relative = f"prompts/{slug}_prompt.txt"
        memory_file = os.path.join(DATA_DIR, memory_relative)
        prompt_file = os.path.join(DATA_DIR, prompt_relative)

        if not custom_prompt:
            custom_prompt = "Mantieni un tono cordiale e professionale."

        try:
            os.makedirs(os.path.dirname(memory_file), exist_ok=True)
            os.makedirs(os.path.dirname(prompt_file), exist_ok=True)

            with open(prompt_file, "w", encoding="utf-8") as file:
                file.write(
                    f"Ti chiami {character_name}.\n\n"
                    f"{custom_prompt}"
                )

            with open(memory_file, "w", encoding="utf-8") as file:
                json.dump([], file, ensure_ascii=False, indent=4)

            CHARACTERS[character_name] = {
                "slug": slug,
                "title": character_title,
                "default_model": self.cmb_model.currentText(),
                "memory": memory_relative,
                "prompt": prompt_relative,
                "image": ""
            }

            if dialog.selected_image_path:
                image_relative = self.copy_character_image(
                    slug,
                    dialog.selected_image_path
                )
                CHARACTERS[character_name]["image"] = image_relative

            save_characters()

            self.cmb_character.blockSignals(True)
            self.cmb_character.addItem(
                self.format_character_combo_label(character_name),
                character_name
            )
            index = self.cmb_character.findData(character_name)
            if index >= 0:
                self.cmb_character.setCurrentIndex(index)
            self.cmb_character.blockSignals(False)

            self.change_character(character_name)

        except Exception as e:
            QMessageBox.critical(
                self,
                "Errore",
                f"Impossibile creare il personaggio:\n{e}"
            )

    def edit_character(self):

        if not self.character_name:
            QMessageBox.warning(
                self,
                "Personaggio mancante",
                "Seleziona un personaggio da modificare."
            )
            return

        dialog = AddCharacterDialog(
            self,
            character_name=self.character_name
        )

        if not dialog.exec():
            return

        character_title = dialog.title_editor.text().strip()
        custom_prompt = dialog.prompt_editor.toPlainText().strip()

        if not custom_prompt:
            QMessageBox.warning(
                self,
                "Personalità mancante",
                "Inserisci una descrizione della personalità."
            )
            return

        try:
            CHARACTERS[self.character_name]["title"] = character_title

            if dialog.selected_image_path:
                config = CHARACTERS[self.character_name]
                image_relative = self.copy_character_image(
                    config["slug"],
                    dialog.selected_image_path
                )
                if image_relative:
                    config["image"] = image_relative

            save_characters()

            with open(
                self.get_prompt_file(),
                "w",
                encoding="utf-8"
            ) as file:
                file.write(custom_prompt)

            index = self.cmb_character.findData(self.character_name)
            if index >= 0:
                self.cmb_character.setItemText(
                    index,
                    self.format_character_combo_label(self.character_name)
                )

            self.system_prompt = custom_prompt
            if self.messages and self.messages[0].get("role") == "system":
                self.messages[0]["content"] = custom_prompt
            else:
                self.messages.insert(
                    0,
                    {
                        "role": "system",
                        "content": custom_prompt
                    }
                )

            self.update_character_name_label()
            self.load_character_image()
            self.save_memory()
            QMessageBox.information(
                self,
                "Personaggio modificato",
                f"{self.character_name} è stato aggiornato."
            )

        except Exception as e:
            QMessageBox.critical(
                self,
                "Errore",
                f"Impossibile modificare il personaggio:\n{e}"
            )
            
    def update_message_counter(self):

        self.lbl_messages.setText( f"Messaggi: {len(self.messages)}" )

    def delete_character(self):

        character_name = self.character_name
        if not character_name:
            QMessageBox.warning(
                self,
                "Personaggio mancante",
                "Seleziona un personaggio da eliminare."
            )
            return

        if len(CHARACTERS) <= 1:
            QMessageBox.warning(
                self,
                "Impossibile eliminare",
                "Deve restare almeno un personaggio."
            )
            return

        answer = QMessageBox.question(
            self,
            "Elimina personaggio",
            (
                f"Vuoi eliminare definitivamente {character_name} "
                "? L'azione comporterà la perdita della memoria, della personalità e dell'immagine."
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        config = CHARACTERS[character_name]
        memory_file = os.path.join(DATA_DIR, config["memory"])
        prompt_file = os.path.join(DATA_DIR, config["prompt"])
        character_image_file = self.get_character_image_file()

        try:
            for file_path in (memory_file, prompt_file, character_image_file):
                if os.path.isfile(file_path):
                    os.remove(file_path)

            if os.path.isdir(ARCHIVES_DIR):
                for filename in os.listdir(ARCHIVES_DIR):
                    if not filename.endswith(".json"):
                        continue
                    archive_file = os.path.join(ARCHIVES_DIR, filename)
                    try:
                        with open(archive_file, "r", encoding="utf-8") as file:
                            archive = json.load(file)
                        if archive.get("character") == character_name:
                            os.remove(archive_file)
                    except Exception:
                        continue

            CHARACTERS.pop(character_name)

            save_characters()

            self.cmb_character.blockSignals(True)
            index = self.cmb_character.findData(character_name)
            if index >= 0:
                self.cmb_character.removeItem(index)

            if self.cmb_character.count() > 0:
                self.cmb_character.setCurrentIndex(0)
                next_character = self.cmb_character.itemData(0)
            else:
                next_character = ""
            self.cmb_character.blockSignals(False)

            if next_character:
                self.change_character(next_character)

        except Exception as e:
            QMessageBox.critical(
                self,
                "Errore",
                f"Impossibile eliminare il personaggio:\n{e}"
            )

    def change_character(self, character_name):

        if not character_name:
            self.character_name = ""
            self.info_label.setText("AI Locale")
            self.sidebar_character_title.setText("")
            self.setWindowTitle("Paoletta HUB - AI Locale")
            SETTINGS["character"] = ""
            save_settings()
            self.system_prompt = ""
            self.active_conversation_id = uuid.uuid4().hex
            self.messages = []
            self.chat.clear()
            self.load_character_image()
            self.update_character_name_label()
            self.update_message_counter()
            return

        self.save_memory()
        self.character_name = character_name
        self.info_label.setText(character_name.upper())
        self.update_character_name_label()
        self.setWindowTitle(f"Paoletta HUB - AI Locale. Personaggio: {character_name}")
        SETTINGS["character"] = character_name
        save_settings()

        self.cmb_model.blockSignals(True)
        self.refresh_models()
        SETTINGS["model"] = self.cmb_model.currentText()
        save_settings()
        self.cmb_model.blockSignals(False)

        self.system_prompt = self.read_character_prompt()
        self.active_conversation_id = uuid.uuid4().hex
        self.messages = [
            {
                "role": "system",
                "content": self.system_prompt
            }
        ]
        self.save_memory()
        self.load_character_image()
        self.render_chat()
        self.update_message_counter()

    def reload_prompt(self):

        try:

            with open(
                self.get_prompt_file_for_read(),
                "r",
                encoding="utf-8"
            ) as file:

                self.system_prompt = file.read()

            self.update_character_name_label()

            if self.messages and self.messages[0].get("role") == "system":
                self.messages[0]["content"] = self.system_prompt
            else:
                self.messages.insert(
                    0,
                    {
                        "role": "system",
                        "content": self.system_prompt
                    }
                )

            self.save_memory()

            self.chat.append(
                "<b style='color:#77c98b;'>Sistema:</b> Prompt ricaricato."
            )

        except Exception as e:

            self.chat.append(
                f"<b style='color:#ff7b7b;'>Errore:</b> "
                f"{html.escape(str(e))}"
            )

    # ======================================================
    # CHAT
    # ======================================================

    def new_chat(self):

        if not self.character_name:
            QMessageBox.warning(
                self,
                "Personaggio mancante",
                "Seleziona un personaggio prima di iniziare una nuova chat."
            )
            return

        if any(
            message.get("role") in ("user", "assistant")
            for message in getattr(self, "messages", [])
        ):
            self.archive_current_conversation()
            self.save_memory()
        self.chat.clear()
        self.active_conversation_id = uuid.uuid4().hex

        self.messages = [
            {
                "role": "system",
                "content": self.system_prompt
            }
        ]

        self.save_memory()

        self.append_chat_message(
            "assistant",
            "Ciao!... Inizia a scrivere qui i tuoi messaggi."
        )

        self.update_message_counter()

    def render_chat(self):

        self.chat.clear()
        conversation_messages = [
            message for message in self.messages
            if message.get("role") in ("user", "assistant")
        ]

        if not conversation_messages:
            if self.character_name:
                self.append_chat_message(
                    "assistant",
                    "Ciao!... Inizia a scrivere qui i tuoi messaggi."
                )
            else:
                self.chat.append(
                    '<div style="text-align:center;color:#aab3bf;'
                    'margin-top:20px;">'
                    "Seleziona un personaggio per iniziare."
                    "</div>"
                )
            return

        for message in conversation_messages:
            self.append_chat_message(
                message["role"],
                message.get("content", "")
            )

    def format_chat_content(self, text):
        text = str(text)
        text = "".join(
            character
            for character in text
            if character in "\t\n\r" or ord(character) >= 32
        )
        parts = re.split(r"```([^\n]*)\n?(.*?)```", text, flags=re.DOTALL)
        rendered = []

        for index in range(0, len(parts), 3):
            plain_text = parts[index]
            if plain_text:
                escaped = html.escape(plain_text)
                escaped = re.sub(
                    r"\*\*(.+?)\*\*",
                    r"<b>\1</b>",
                    escaped
                )
                escaped = re.sub(
                    r"`([^`]+)`",
                    lambda match: (
                        '<span style="background:#30343a;padding:1px 4px;'
                        "font-family:'Courier New';\">"
                        f"{match.group(1)}</span>"
                    ),
                    escaped
                )
                escaped = escaped.replace("\n", "<br>")
                rendered.append(
                    f'<div style="white-space:pre-wrap;">{escaped}</div>'
                )

            if index + 2 < len(parts):
                language = parts[index + 1].strip()
                code = parts[index + 2]
                language_label = html.escape(language or "codice")
                escaped_code = html.escape(code)
                rendered.append(
                    '<div style="margin:8px 0;padding:0;border:1px solid #3d434b;'
                    'border-radius:6px;background:#202328;">'
                    f'<div style="padding:4px 8px;color:#aab3bf;font-size:12px;">'
                    f'{language_label}</div>'
                    '<pre style="margin:0;padding:10px 12px;background:#101214;'
                    f"color:#f3f3f3;font-family:'{CODE_FONT_FAMILY}';"
                    f'font-size:14px;white-space:pre-wrap;">'
                    f'{escaped_code}</pre></div>'
                )

        return "".join(rendered)

    def append_chat_message(self, role, text):
        content = self.format_chat_content(text)

        if role == "user":
            label = "Tu"
            border = "#56a8ff"
            background = "#1d3448"
        else:
            label = self.character_name
            border = "#77c98b"
            background = "#1f3828"

        html_message = (
            '<table width="100%" cellpadding="0" cellspacing="0" '
            'style="margin:6px 0;"><tr><td>'
            f'<div style="border-left:4px solid {border};'
            f'background:{background};padding:8px 10px;border-radius:4px;">'
            f'<div style="color:{border};font-weight:bold;margin-bottom:5px;">'
            f'{html.escape(label)}</div>'
            f'{content}</div>'
            '</td></tr></table>'
        )
        self.chat.append(html_message)

    def send_message(self):

        prompt = self.input.toPlainText().strip()

        if not self.character_name:
            QMessageBox.warning(
                self,
                "Personaggio mancante",
                "Seleziona un personaggio prima di inviare un messaggio."
            )
            return

        if not prompt:
            return

        if self.cmb_model.currentText() == MODEL_PLACEHOLDER_TEXT:
            QMessageBox.warning(
                self,
                "Modello mancante",
                "Seleziona un modello disponibile prima di inviare un messaggio."
            )
            return

        self.messages.append(
            {
                "role": "user",
                "content": prompt
            }
        )

        self.append_chat_message("user", prompt)

        self.input.clear()

        self.btn_send.setEnabled(False)
        self.input.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.streaming_text = ""
        self.streaming_started = False

        self.lbl_status.setText(
            f"{self.character_name} sta scrivendo..."
        )
        self.start_typing_indicator()

        self.thread = QThread()

        self.worker = OllamaWorker(
            self.messages.copy(),
            self.cmb_model.currentText()
        )

        self.worker.moveToThread( self.thread )

        self.thread.started.connect( self.worker.run )

        self.worker.finished.connect( self.on_response )
        self.worker.chunk.connect(self.on_response_chunk)

        self.worker.error.connect( self.on_error )
        self.worker.cancelled.connect(self.on_cancelled)

        self.worker.finished.connect( self.thread.quit )

        self.worker.error.connect( self.thread.quit )
        self.worker.cancelled.connect(self.thread.quit)

        self.worker.finished.connect( self.worker.deleteLater )

        self.worker.error.connect( self.worker.deleteLater )
        self.worker.cancelled.connect(self.worker.deleteLater)

        self.thread.finished.connect( self.thread.deleteLater )

        self.thread.start()

    def start_typing_indicator(self):
        self.typing_dot_count = 0
        self.typing_line_count = 0
        self.typing_completed_cycles = 0
        self.typing_started_at = time.monotonic()
        self.typing_line_started_at = time.monotonic()
        self.typing_completed_seconds = 0.0
        self.first_response_received = False
        self.update_typing_indicator()
        self.typing_timer.start()

    def stop_typing_indicator(self):
        self.typing_timer.stop()
        self.typing_line_count = 0
        self.update_typing_elapsed()

    def format_typing_elapsed(self, elapsed_seconds):
        elapsed_seconds = max(0, int(elapsed_seconds))
        if elapsed_seconds < 60:
            return f"{elapsed_seconds} s"

        minutes, seconds = divmod(elapsed_seconds, 60)
        if seconds == 0:
            return f"{minutes} min"
        return f"{minutes} min {seconds} s"

    def update_typing_elapsed(self):
        elapsed_text = self.format_typing_elapsed(
            self.typing_completed_seconds
        )
        self.lbl_typing_elapsed.setText(
            f"Tempo di Risposta in: {elapsed_text}"
        )

    def update_typing_indicator(self):
        if self.typing_line_count >= 20:
            self.typing_line_count = 1
            self.typing_completed_cycles += 1
            if (
                not self.first_response_received
                and self.typing_line_started_at is not None
            ):
                elapsed = time.monotonic() - self.typing_line_started_at
                self.typing_completed_seconds += elapsed
            self.typing_line_started_at = time.monotonic()
        else:
            self.typing_line_count += 1

        if (
            not self.first_response_received
            and self.typing_started_at is not None
        ):
            self.typing_completed_seconds = (
                time.monotonic() - self.typing_started_at
            )

        dots = "•" * self.typing_line_count
        self.lbl_status.setText(
            f"{self.character_name} sta scrivendo{dots}"
        )
        self.update_typing_elapsed()
        self.typing_dot_count += 1

    def on_response_chunk(self, chunk):
        if chunk.strip() and not self.first_response_received:
            self.first_response_received = True
            if self.typing_started_at is not None:
                self.typing_completed_seconds = (
                    time.monotonic() - self.typing_started_at
                )
            self.update_typing_elapsed()

        if not self.streaming_started:
            self.streaming_started = True
            self.messages.append(
                {
                    "role": "assistant",
                    "content": ""
                }
            )

        self.streaming_text += chunk
        self.messages[-1]["content"] = self.streaming_text
        self.render_chat()
        self.chat.verticalScrollBar().setValue(
            self.chat.verticalScrollBar().maximum()
        )
        self.chat.ensureCursorVisible()

    def on_response(self, text):
        if (
            self.messages
            and self.messages[-1].get("role") == "assistant"
            and self.streaming_started
        ):
            self.messages[-1]["content"] = text
        else:
            self.messages.append(
                {
                    "role": "assistant",
                    "content": text
                }
            )

        if len(self.messages) > self.MAX_MESSAGES:

            self.messages = (
                [self.messages[0]] +
                self.messages[
                    -(self.MAX_MESSAGES - 1):
                ]
            )

        self.save_memory()

        self.streaming_started = False
        self.streaming_text = ""
        self.render_chat()

        self.stop_typing_indicator()
        self.lbl_status.setText("Risposta Pronta")

        self.btn_send.setEnabled(True)
        self.input.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.input.setFocus()

        self.update_message_counter()

    def on_error(self, message):

        if (
            self.messages
            and self.messages[-1].get("role") == "assistant"
            and self.streaming_started
        ):
            self.messages.pop()
        self.streaming_started = False
        self.streaming_text = ""
        self.render_chat()
        self.chat.append(
            f"<b style='color:#ff7b7b;'>Errore:</b> "
            f"{html.escape(str(message))}"
        )

        self.stop_typing_indicator()
        self.lbl_status.setText("Risposta Pronta")

        self.btn_send.setEnabled(True)
        self.input.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.input.setFocus()

    def cancel_request(self):

        if self.worker is not None:
            self.worker.cancel()

        if (
            self.messages
            and self.messages[-1].get("role") == "assistant"
            and self.streaming_started
        ):
            self.messages.pop()
        if self.messages and self.messages[-1].get("role") == "user":
            self.messages.pop()

        self.save_memory()
        self.streaming_started = False
        self.streaming_text = ""
        self.render_chat()
        self.stop_typing_indicator()
        self.lbl_status.setText("Richiesta annullata")
        self.btn_send.setEnabled(True)
        self.input.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.input.setFocus()
        self.update_message_counter()

    def on_cancelled(self):

        if (
            self.messages
            and self.messages[-1].get("role") == "assistant"
            and self.streaming_started
        ):
            self.messages.pop()
        self.streaming_started = False
        self.streaming_text = ""
        self.render_chat()
        self.stop_typing_indicator()
        self.lbl_status.setText("Risposta Pronta")
        self.btn_send.setEnabled(True)
        self.input.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.input.setFocus()

    # ======================================================
    # CHIUSURA
    # ======================================================

    def closeEvent(self, event):

        if self.worker is not None:
            self.worker.cancel()
        self.stop_typing_indicator()
        self.save_memory()
        SETTINGS["character"] = self.character_name
        SETTINGS["model"] = self.cmb_model.currentText()
        save_settings()
        if self.character_name:
            CHARACTERS.setdefault(self.character_name, {})["default_model"] = (
                self.cmb_model.currentText()
            )
            save_characters()

        event.accept()


if __name__ == "__main__":

    app = QApplication(sys.argv)
    app_icon_path = os.path.join(
        DISTRIBUTED_IMAGES_DIR,
        "icona.ico"
    )
    app_icon = QIcon(app_icon_path)
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    window = MainWindow()
   
    window.show()

    sys.exit(app.exec())