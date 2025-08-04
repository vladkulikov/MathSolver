import re
import time
import sys
import pyautogui
import pytesseract
import keyboard
import uuid
from pynput import mouse
from PIL import ImageGrab
from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout,
                             QPushButton, QLabel, QWidget, QTextEdit, QMessageBox)
from PyQt5.QtCore import QThread, pyqtSignal, Qt

# Конфигурация Tesseract OCR
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# Разрешенный MAC-адрес
ALLOWED_MAC = ""

class MathSolverApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.chat_area = None
        self.selection_step = 0  # 0 - не активно, 1 - ждем первый клик, 2 - ждем второй клик
        self.first_click = None
        self.mouse_listener = None
        self.init_ui()

    def init_ui(self):
        """Инициализация пользовательского интерфейса"""
        self.setWindowTitle('Perfect World Math Solver')
        self.setGeometry(300, 300, 500, 400)

        # Создание виджетов
        self.status_label = QLabel('Статус: Остановлен')
        self.area_label = QLabel('Выбранная область: Не выбрана')
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.select_area_btn = QPushButton('Выбрать область чата (F2)')
        self.toggle_btn = QPushButton('Старт (F3)')
        self.toggle_btn.setEnabled(False)

        # Настройка компоновки
        main_layout = QVBoxLayout()
        main_layout.addWidget(self.status_label)
        main_layout.addWidget(self.area_label)
        main_layout.addWidget(self.select_area_btn)
        main_layout.addWidget(self.toggle_btn)
        main_layout.addWidget(QLabel('Лог работы:'))
        main_layout.addWidget(self.log_output)

        container = QWidget()
        container.setLayout(main_layout)
        self.setCentralWidget(container)

        # Подключение сигналов
        self.select_area_btn.clicked.connect(self.start_area_selection)
        self.toggle_btn.clicked.connect(self.toggle_worker)
        self.setup_hotkeys()

    def setup_hotkeys(self):
        """Настройка горячих клавиш"""
        keyboard.add_hotkey('f2', self.start_area_selection)
        keyboard.add_hotkey('f3', self.toggle_worker)
        keyboard.add_hotkey('esc', self.cancel_selection)

    def start_area_selection(self):
        """Начало процесса выбора области"""
        if self.selection_step > 0:
            return

        self.log_message("Кликните ЛКМ в левый верхний угол области чата")
        self.selection_step = 1
        self.first_click = None
        self.hide()

        # Запуск слушателя мыши
        self.mouse_listener = mouse.Listener(on_click=self.on_click)
        self.mouse_listener.start()

    def cancel_selection(self):
        """Отмена выбора области"""
        if self.selection_step > 0:
            self.selection_step = 0
            self.first_click = None
            if self.mouse_listener:
                self.mouse_listener.stop()
            self.log_message("Выбор области отменен")
            self.show()

    def on_click(self, x, y, button, pressed):
        """Обработчик кликов мыши при выборе области"""
        if button == mouse.Button.left and pressed and self.selection_step > 0:
            if self.selection_step == 1:
                self.first_click = (x, y)
                self.log_message("Первый угол установлен. Кликните ЛКМ в правый нижний угол")
                self.selection_step = 2
            elif self.selection_step == 2:
                self.process_area_selection(x, y)

    def process_area_selection(self, x, y):
        """Обработка выбранной области"""
        x1 = min(self.first_click[0], x)
        y1 = min(self.first_click[1], y)
        x2 = max(self.first_click[0], x)
        y2 = max(self.first_click[1], y)

        if (x2 - x1) > 50 and (y2 - y1) > 20:
            self.chat_area = (x1, y1, x2, y2)
            self.area_label.setText(f"Выбранная область: {self.chat_area}")
            self.toggle_btn.setEnabled(True)
            self.log_message(f"Область чата установлена: {self.chat_area}")
        else:
            self.log_message("Область слишком маленькая, попробуйте еще раз")

        self.complete_selection()

    def complete_selection(self):
        """Завершение процесса выбора области"""
        self.selection_step = 0
        if self.mouse_listener:
            self.mouse_listener.stop()
        self.show()

    def toggle_worker(self):
        """Переключение состояния работы скрипта"""
        if self.worker and self.worker.isRunning():
            self.stop_worker()
        else:
            self.start_worker()

    def start_worker(self):
        """Запуск рабочего потока"""
        if not self.chat_area:
            self.log_message("Ошибка: Сначала выберите область чата")
            return

        self.worker = Worker(self.chat_area)
        self.worker.update_signal.connect(self.update_status)
        self.worker.result_signal.connect(self.log_message)
        self.worker.start()

        self.status_label.setText('Статус: Работает')
        self.toggle_btn.setText('Стоп (F3)')
        self.select_area_btn.setEnabled(False)

    def stop_worker(self):
        """Остановка рабочего потока"""
        if self.worker:
            self.worker.stop()
            self.status_label.setText('Статус: Остановлен')
            self.toggle_btn.setText('Старт (F3)')
            self.select_area_btn.setEnabled(True)
            self.log_message("Скрипт остановлен")

    def update_status(self, message):
        """Обновление статуса"""
        self.status_label.setText(f"Статус: {message}")

    def log_message(self, message):
        """Логирование сообщений"""
        self.log_output.append(message)
        self.log_output.ensureCursorVisible()

    def closeEvent(self, event):
        """Обработчик закрытия окна"""
        self.stop_worker()
        if self.mouse_listener:
            self.mouse_listener.stop()
        keyboard.unhook_all_hotkeys()
        event.accept()


class Worker(QThread):
    update_signal = pyqtSignal(str)
    result_signal = pyqtSignal(str)

    # Операторы для математических выражений
    OPERATORS = {
        'multiply': ['*', '⋅', '∗', '°', "'", '‘', '`'],
        'other': ['+', '-', '/', '^']
    }

    def __init__(self, chat_area):
        super().__init__()
        self.chat_area = chat_area
        self.running = False
        self.seen_messages = set()
        self.all_ops = [op for group in self.OPERATORS.values() for op in group]

    def run(self):
        """Основной цикл обработки сообщений"""
        self.running = True
        self.seen_messages.clear()

        while self.running:
            try:
                chat_text = self.get_chat_text()
                self.process_messages(chat_text)
                time.sleep(0.001)
            except Exception as e:
                self.update_signal.emit(f"Ошибка: {str(e)}")
                time.sleep(0.001)

    def process_messages(self, chat_text):
        """Обработка сообщений чата"""
        for message in chat_text.split('\n'):
            message = message.strip()
            if not message or message in self.seen_messages:
                continue

            if answer := self.solve_math_expression(message):
                self.result_signal.emit(f"Решено: {message} → {answer}")
                self.send_answer(answer)
                sys.exit(-1)

            self.update_message_cache(message)

    def update_message_cache(self, message):
        """Обновление кэша сообщений"""
        self.seen_messages.add(message)
        if len(self.seen_messages) > 30:
            self.seen_messages.pop()

    def solve_math_expression(self, text):
        """Решение математического выражения"""
        expr = self.extract_math_expression(text.replace('"', '*').replace("'", '*'))
        if not expr:
            return None

        expr = self.normalize_expression(expr)
        if expr.count('(') != expr.count(')'):
            return None

        return self.calculate_expression(expr)

    def extract_math_expression(self, text):
        """Извлечение математического выражения из текста"""
        op_pattern = r'[' + re.escape(''.join(self.all_ops)) + r']'
        pattern = fr'(?:\([^=]+?\)|(?:\d+|\([^=]+?\))(?:\s*{op_pattern}\s*(?:\d+|\([^=]+?\)))+)'

        matches = re.finditer(pattern, text)
        expressions = [m.group(0).strip() for m in matches
                       if self.is_valid_expression(m.group(0))]

        return max(expressions, key=lambda x: (-len(x), -x.count('('))) if expressions else None

    def is_valid_expression(self, expr):
        """Проверка валидности выражения"""
        return (expr.count('(') == expr.count(')') and
                sum(c.isdigit() for c in expr) >= 2 and
                any(op in expr for op in self.all_ops))

    def normalize_expression(self, expr):
        """Нормализация выражения"""
        if not expr:
            return None

        replacements = {
            '×': '*',  '⋅': '*', '∗': '*',
            '°': '*', "'": '*', '‘': '*', '`': '*'
        }
        for old, new in replacements.items():
            expr = expr.replace(old, new)
        return expr.replace(' ', '')

    def calculate_expression(self, expr):
        """Вычисление выражения"""
        try:
            while '(' in expr:
                expr = self.process_brackets(expr)
                if expr is None:
                    return None

            return self.calculate_simple(expr)
        except:
            return None

    def process_brackets(self, expr):
        """Обработка выражений в скобках"""
        start = expr.rfind('(')
        end = expr.find(')', start)
        if end == -1:
            return None

        sub_expr = expr[start + 1:end]
        sub_result = self.calculate_simple(sub_expr)
        return expr[:start] + str(sub_result) + expr[end + 1:] if sub_result is not None else None

    def calculate_simple(self, expr):
        """Вычисление простого выражения без скобок"""
        try:
            tokens = self.tokenize(expr)
            for ops in [['^'], ['*', '/'], ['+', '-']]:
                tokens = self.process_operations(tokens, ops)
            return self.format_result(tokens[0])
        except:
            return None

    def tokenize(self, expr):
        """Разбиение выражения на токены"""
        tokens = []
        i = 0
        while i < len(expr):
            if expr[i] in '+-*/^':
                tokens.append(expr[i])
                i += 1
            else:
                num = ''
                while i < len(expr) and (expr[i].isdigit() or expr[i] == '.'):
                    num += expr[i]
                    i += 1
                if num:
                    tokens.append(float(num) if '.' in num else int(num))
        return tokens

    def process_operations(self, tokens, ops):
        """Обработка операций с заданным приоритетом"""
        i = 0
        while i < len(tokens):
            if isinstance(tokens[i], str) and tokens[i] in ops:
                tokens = self.apply_operation(tokens, i)
                i -= 1
            i += 1
        return tokens

    def apply_operation(self, tokens, i):
        """Применение операции к токенам"""
        op = tokens[i]
        left = tokens[i - 1]
        right = tokens[i + 1]

        operations = {
            '^': lambda x, y: x ** y,
            '*': lambda x, y: x * y,
            '/': lambda x, y: x / y,
            '+': lambda x, y: x + y,
            '-': lambda x, y: x - y
        }

        result = operations[op](left, right)
        tokens[i - 1:i + 2] = [result]
        return tokens

    def format_result(self, result):
        """Форматирование результата"""
        return int(result) if isinstance(result, float) and result.is_integer() else result

    def get_chat_text(self):
        """Получение текста из области чата"""
        screenshot = ImageGrab.grab(bbox=self.chat_area)
        return pytesseract.image_to_string(screenshot, lang='rus+eng')

    def send_answer(self, answer):
        """Отправка ответа в чат"""
        pyautogui.press('enter')
        time.sleep(0.25)
        pyautogui.write(str(answer))
        pyautogui.press('enter')
        pyautogui.press('enter')


def get_mac_address():
    """Получает MAC-адрес текущего устройства."""
    mac_num = uuid.getnode()
    if (mac_num >> 40) & 0x01:  # Если MAC рандомный (например, в Windows)
        return None
    mac = ':'.join(['{:02x}'.format((mac_num >> elements) & 0xff) for elements in range(0, 8 * 6, 8)][::-1])
    return mac


def validate_system():
    """Проверяет, совпадает ли MAC с разрешенным."""
    errors = []
    # Проверка MAC
    current_mac = get_mac_address()
    if not current_mac:
        errors.append("Не удалось получить MAC-адрес.")
    elif current_mac.lower() != ALLOWED_MAC.lower():
        errors.append(f"Доступ запрещен. Неверный MAC: {current_mac} (ожидался {ALLOWED_MAC})")

    return errors


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # Проверка Tesseract OCR
    try:
        pytesseract.get_tesseract_version()
    except Exception as e:
        QMessageBox.critical(None, "Ошибка", f"Tesseract OCR не установлен или путь не настроен!\n{e}")
        sys.exit(1)

    # Проверка MAC
    system_errors = validate_system()
    if system_errors:
        error_msg = "\n".join(system_errors)
        QMessageBox.critical(None, "Ошибка доступа", error_msg)
        sys.exit(1)

    # Если все проверки пройдены — запуск приложения
    window = MathSolverApp()
    window.show()
    sys.exit(app.exec_())
