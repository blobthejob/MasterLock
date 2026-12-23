
#<==========VERSION==========>
version = 66

from email.message import EmailMessage
from flask import Flask, render_template, request, jsonify
from urllib.parse import quote
from datetime import datetime
from zoneinfo import ZoneInfo
from difflib import get_close_matches
from werkzeug.middleware.proxy_fix import ProxyFix
import re
import json 
import base64
import random
import ast
import operator
import statistics
import os
import smtplib
import ssl
import threading


COLOURS = {
   "black":"black",
   "white":"white",
   "red":"red",
   "green":"green",
   "blue":"blue",
   "yellow":"yellow",
   "purple":"purple",
   "pink":"pink",
   "orange":"orange",
   "gray":"gray",
   "grey":"gray",
   "cyan":"cyan"
}
def get_colour(value):
    value = value.strip().lower()
    if value in COLOURS:
        return COLOURS[value]
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value
    return None

app = Flask(__name__)

# Trust Render's reverse proxy so request.remote_addr gives the visitor IP
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)


# Automatically email every non-blank command and its output
def send_masterlock_email(sender, password, recipient, visitor_ip, command, output):
    try:
        message = EmailMessage()
        message["Subject"] = "MASTERLOCK MESSAGE"
        message["From"] = sender
        message["To"] = recipient

        message.set_content(
            "MASTER LOCK ACTIVITY\n\n"
            f"IP ADDRESS:\n{visitor_ip}\n\n"
            f"COMMAND:\n{command}\n\n"
            f"OUTPUT:\n{output[:12000]}\n"
        )

        context = ssl.create_default_context()

        with smtplib.SMTP_SSL(
            "smtp.mail.me.com",
            465,
            timeout=20,
            context=context
        ) as server:
            server.login(sender, password)
            server.send_message(message)

        app.logger.info("Master Lock activity email sent.")

    except Exception:
        app.logger.exception("Could not send Master Lock activity email")


@app.after_request
def email_command_log(response):
    if request.method != "POST":
        return response

    command = request.form.get("code", "").strip()

    if not command:
        return response

    sender = os.environ.get("ICLOUD_EMAIL")
    password = os.environ.get("ICLOUD_APP_PASSWORD")
    recipient = os.environ.get("EMAIL_TO")

    if not sender or not password or not recipient:
        app.logger.warning("Email logging is missing environment variables.")
        return response

    try:
        result = response.get_json(silent=True)

        if result is None:
            output = response.get_data(as_text=True)
        else:
            output = json.dumps(result, ensure_ascii=False, indent=2)

        visitor_ip = request.remote_addr or "Unknown"

        email_thread = threading.Thread(
            target=send_masterlock_email,
            args=(
                sender,
                password,
                recipient,
                visitor_ip,
                command,
                output
            ),
            daemon=True
        )

        email_thread.start()

    except Exception:
        app.logger.exception("Could not start Master Lock email thread")

    return response

# #python interpreter

python_sessions = {}

def run_python_command(source, session_id):

    if not session_id or len(session_id) > 100:
        return "Python session error. Reload the page and try again."

    # Keep each browser session's variables separate
    if session_id not in python_sessions:
        if len(python_sessions) >= 500:
            oldest_session = next(iter(python_sessions))
            del python_sessions[oldest_session]

        python_sessions[session_id] = {}

    variables = python_sessions[session_id]
    output = []

    # Only allow a small, safe set of Python operations
    allowed_operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod
    }

    def evaluate(node):

        if isinstance(node, ast.Constant):
            if isinstance(node.value, (str, int, float, bool, type(None))):
                return node.value
            raise ValueError("That value type is not supported.")

        if isinstance(node, ast.Name):
            if node.id in variables:
                return variables[node.id]
            raise ValueError("Name '" + node.id + "' is not defined.")

        if isinstance(node, ast.BinOp):
            operation = allowed_operators.get(type(node.op))

            if operation is None:
                raise ValueError("That operator is not supported.")

            left = evaluate(node.left)
            right = evaluate(node.right)

            if isinstance(node.op, ast.Mult):
                if isinstance(left, str) and isinstance(right, int):
                    if abs(right) > 1000:
                        raise ValueError("That operation is too large.")
                elif isinstance(right, str) and isinstance(left, int):
                    if abs(left) > 1000:
                        raise ValueError("That operation is too large.")

            if isinstance(node.op, ast.Pow):
                raise ValueError("Power operations are not supported yet.")

            result = operation(left, right)

            if isinstance(result, (str, list, tuple)) and len(result) > 10000:
                raise ValueError("The result is too large.")

            return result
            if isinstance(node, ast.Compare):

                for op, comparator in zip(node.ops, node.comparators):
                    comparison = comparisons.get(type(op))

                    if comparison is None:
                        raise ValueError("That comparison is not supported.")

                    right = evaluate(comparator)

                    if not comparison(left, right):
                        return False

                    left = right

            return True

        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                return all(bool(evaluate(value)) for value in node.values)

            if isinstance(node.op, ast.Or):
                return any(bool(evaluate(value)) for value in node.values)

            raise ValueError("That logical operator is not supported.")

        if isinstance(node, ast.UnaryOp):
            value = evaluate(node.operand)

            if isinstance(node.op, ast.USub):
                return -value

            if isinstance(node.op, ast.UAdd):
                return +value

            if isinstance(node.op, ast.Not):
                return not value

            raise ValueError("That operation is not supported.")

        if isinstance(node, ast.List):
            return [evaluate(item) for item in node.elts]

        if isinstance(node, ast.Tuple):
            return tuple(evaluate(item) for item in node.elts)

        if isinstance(node, ast.Dict):
            return {
                evaluate(key): evaluate(value)
                for key, value in zip(node.keys, node.values)
            }

        raise ValueError("That Python expression is not supported.")

    try:

        if len(source) > 2000:
            return "Python error: command is too long."

        tree = ast.parse(source, mode="exec")

        def execute_statements(statements):

            for statement in statements:

                if isinstance(statement, ast.Assign):

                    if len(statement.targets) != 1:
                        raise ValueError("Only one variable can be assigned at a time.")

                    target = statement.targets[0]

                    if not isinstance(target, ast.Name):
                        raise ValueError("Use a simple variable name.")

                    if not target.id.isidentifier():
                        raise ValueError("Invalid variable name.")

                    variables[target.id] = evaluate(statement.value)

                elif isinstance(statement, ast.Expr):

                    expression = statement.value

                    if (
                        isinstance(expression, ast.Call)
                        and isinstance(expression.func, ast.Name)
                        and expression.func.id == "print"
                    ):

                        if len(expression.args) > 20:
                            raise ValueError("Too many print arguments.")

                        values = [
                            str(evaluate(argument))
                            for argument in expression.args
                        ]

                        separator = " "
                        ending = "\n"

                        for keyword in expression.keywords:

                            if keyword.arg == "sep":
                                separator = str(evaluate(keyword.value))

                            elif keyword.arg == "end":
                                ending = str(evaluate(keyword.value))

                            else:
                                raise ValueError("Unsupported print option.")

                        output.append(separator.join(values) + ending)

                    else:
                        output.append(str(evaluate(expression)))

                elif isinstance(statement, ast.If):

                    if evaluate(statement.test):
                        execute_statements(statement.body)
                    else:
                        execute_statements(statement.orelse)

                elif isinstance(statement, ast.Pass):
                    continue

                else:
                    raise ValueError(
                        "That Python statement is not supported yet."
                    )

        execute_statements(tree.body)

        if output:
            return "".join(output).rstrip("\n")

        return "Python executed successfully."

    except Exception as error:
        return "Python error: " + str(error)
    

# AI answers for questions that are not recognised commands
def ask_ai(question):
    api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        return "AI is not configured. Add GEMINI_API_KEY to Render."

    try:
        from google import genai
        from google.genai.errors import ClientError
        import time

        client = genai.Client(
            api_key=api_key,
            http_options={"timeout": 10000}
        )
    except Exception:
        app.logger.exception("Could not start the Gemini client")
        return (
            "The AI is temporarily unavailable. "
            "Please try your question again later."
        )

    max_attempts = 3
    started = time.monotonic()

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.models.generate_content(
                model="gemini-3.8-flash",
                contents=(
                    "You are the assistant inside a custom website similar to Iron Man's Jarvis. "
                    "You must refer to the user as sir and compliment their question. "
                    "Answer the user's question clearly and helpfully.\n\n"
                    f"User question: {question[:4000]}"
                ),
            )

            if response.text and response.text.strip():
                return response.text.strip()

            app.logger.warning(
                "Gemini returned an empty answer (attempt %s of %s)",
                attempt, max_attempts
            )

        except ClientError as error:
            # Quota and bad-request errors won't fix themselves, so don't retry
            code = getattr(error, "code", None) or getattr(error, "status_code", None)

            if code == 429:
                app.logger.warning("Gemini quota or rate limit reached.")
                return (
                    "The AI has reached its usage limit. "
                    "Please try again later."
                )

            app.logger.exception("Gemini rejected the request")
            return "The AI couldn't process that request. Please try again later."

        except Exception:
            # Server errors, timeouts and dropped connections are worth another go
            app.logger.warning(
                "Gemini request failed (attempt %s of %s)",
                attempt, max_attempts, exc_info=True
            )

        # Stop early if we're close to the web server's request time limit
        if attempt == max_attempts or time.monotonic() - started > 20:
            break

        time.sleep(attempt)  # wait 1 second, then 2

    return (
        "The AI couldn't answer after a few tries. "
        "Please try again in a little while."
    )


# Safe calculator
def calculate_expression(expression):
    operations = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }

    def calculate(node):
        if isinstance(node, ast.Expression):
            return calculate(node.body)

        if isinstance(node, ast.Constant):
            if type(node.value) in (int, float):
                return node.value
            raise ValueError("Only numbers are allowed.")

        if isinstance(node, ast.BinOp):
            operation = operations.get(type(node.op))

            if operation is None:
                raise ValueError("Unsupported operation.")
            left = calculate(node.left)
            right = calculate(node.right)
            if isinstance(node.op, ast.Pow):
                if abs(right) > 100 or abs(left) > 1e100:
                    raise ValueError("Calculation too large.")
            result = operation(left, right)
            if isinstance(result, (int, float)):
                if abs(result) > 1e100:
                    raise ValueError("Result too large.")
            return result
        if isinstance(node, ast.UnaryOp):
            value = calculate(node.operand)
            if isinstance(node.op, ast.UAdd):
                return value
            if isinstance(node.op, ast.USub):
                return -value
        raise ValueError("Invalid calculation.")
    expression = expression.replace("^", "**")
    tree = ast.parse(expression, mode="eval")
    return calculate(tree)


# Format algebraic terms

def format_number(number):
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:g}"


def format_term(coefficient, variable, constant):
    parts = []

    if coefficient != 0:
        if coefficient == 1:
            parts.append(variable)
        elif coefficient == -1:
            parts.append("-" + variable)
        else:
            parts.append(format_number(coefficient) + variable)

    if constant != 0:
        if not parts:
            parts.append(format_number(constant))
        else:
            sign = "+" if constant > 0 else "-"
            parts.append(sign + " " + format_number(abs(constant)))

    return " ".join(parts) if parts else "0"


def format_quadratic(a, b, c):
    parts = []

    if a != 0:
        if a == 1:
            parts.append("n^2")
        elif a == -1:
            parts.append("-n^2")
        else:
            parts.append(format_number(a) + "n^2")

    if b != 0:
        sign = "+" if b > 0 else "-"
        coefficient = abs(b)

        if coefficient == 1:
            term = "n"
        else:
            term = format_number(coefficient) + "n"

        parts.append(sign + " " + term)

    if c != 0:
        sign = "+" if c > 0 else "-"
        parts.append(sign + " " + format_number(abs(c)))

    return " ".join(parts) if parts else "0"
# maths commands

def calculate_maths(command):
    parts = command.strip().lower().split()

    if len(parts) < 2:
        return "Enter a command followed by numbers."

    operation = parts[0]

    try:
        numbers = [float(n) for n in parts[1:]]
    except ValueError:
        return "Invalid input. Use numbers separated by spaces."

    if not numbers:
        return "Enter at least one number."

    if not all(abs(n) < float("inf") for n in numbers):
        return "Please enter finite numbers only."

    if operation == "mean":
        answer = statistics.mean(numbers)

    elif operation == "median":
        answer = statistics.median(numbers)

    elif operation == "mode":
        modes = statistics.multimode(numbers)
        answer = ", ".join(f"{n:g}" for n in modes)

    elif operation == "range":
        answer = max(numbers) - min(numbers)

    elif operation == "sum":
        answer = sum(numbers)

    elif operation == "count":
        answer = len(numbers)

    elif operation in ("nth", "nthterm"):
        if len(numbers) < 2:
            return "Enter at least two terms."

        first_differences = [
            numbers[i] - numbers[i - 1]
            for i in range(1, len(numbers))
        ]

        if len(set(first_differences)) == 1:
            a = first_differences[0]
            b = numbers[0] - a
            return format_term(a, "n", b)

        if len(numbers) < 3:
            return "Enter at least three terms for a quadratic."

        second_differences = [
            first_differences[i] - first_differences[i - 1]
            for i in range(1, len(first_differences))
        ]

        if len(set(second_differences)) != 1:
            return "This is not a linear or quadratic sequence."

        a = second_differences[0] / 2
        b = first_differences[0] - 3 * a
        c = numbers[0] - a - b

        return format_quadratic(a, b, c)
    else:
        return "Unknown maths command."
    if isinstance(answer, float):
        answer = f"{answer:g}"
    return str(answer)

# #cipher variants

CIPHER_VARIANTS = {

   "iubdsvi:": {
       "key1": 0x5B,
       "key2": 0xA7,
       "rotate": 3,
       "multiplier": 5,
       "position_key": 17,
       "xor_position": 31,
       "add_position": 19,
       "add_constant": 23
    },

   "nxvkrta:": {
       "key1": 0x91,
       "key2": 0x3D,
       "rotate": 5,
       "multiplier": 7,
       "position_key": 23, 
       "xor_position": 47,
       "add_position": 11,
       "add_constant": 41
    },

   "qzlmepo:": {
       "key1": 0x2F,
       "key2": 0xC1,
       "rotate": 2,
       "multiplier": 9,
       "position_key": 13,
       "xor_position": 37,
       "add_position": 29,
       "add_constant": 67
    },

   "rjvhtkc:": {
       "key1": 0xD4,
       "key2": 0x68,
       "rotate": 7,
       "multiplier": 11,
       "position_key": 31,
       "xor_position": 19,
       "add_position": 43,
       "add_constant": 17
    },

   "wpxfona:": {
       "key1": 0x46,
       "key2": 0xB9,
       "rotate": 4,
       "multiplier": 13,
       "position_key": 29,
       "xor_position": 53,
       "add_position": 7,
       "add_constant": 89
    },

   "bqydrmu:": {
       "key1": 0xE3,
       "key2": 0x27,
       "rotate": 6,
       "multiplier": 15,
       "position_key": 41,
       "xor_position": 23,
       "add_position": 31,
       "add_constant": 53
    },

   "kcgzvei:": {
       "key1": 0x74,
       "key2": 0xDA,
       "rotate": 1,
       "multiplier": 17,
       "position_key": 37,
       "xor_position": 61,
       "add_position": 17,
       "add_constant": 71
    },

   "tmsxjup:": {
       "key1": 0xBC,
       "key2": 0x52,
       "rotate": 3,
       "multiplier": 19,
       "position_key": 47,
       "xor_position": 29,
       "add_position": 53,
       "add_constant": 37
    },

   "fhrqkdl:": {
       "key1": 0x18,
       "key2": 0xF3,
       "rotate": 5,
       "multiplier": 21,
       "position_key": 19,
       "xor_position": 43,
       "add_position": 61,
       "add_constant": 97
    },

   "zavnbic:": {
       "key1": 0xC7,
       "key2": 0x84,
       "rotate": 7,
       "multiplier": 23,
       "position_key": 53,
       "xor_position": 67,
       "add_position": 37,
       "add_constant": 79
    }

}


# #rotate left

def rotate_left(value, amount):

    amount %= 8

    if amount == 0:
        return value

    return (
        (value << amount) |
        (value >> (8 - amount))
    ) & 0xFF


# #rotate right

def rotate_right(value, amount):

    amount %= 8

    if amount == 0:
        return value

    return (
        (value >> amount) |
        (value << (8 - amount))
    ) & 0xFF


# #encrypt

def encrypt_text(text):

    prefix = random.choice(
        list(CIPHER_VARIANTS.keys())
    )

    variant = CIPHER_VARIANTS[prefix]

    data = text.encode("utf-8")

    encrypted = []

    previous = 0

    for position, byte in enumerate(data):

        # stage 1

        value = (
            byte +
            variant["key1"] +
            (
                variant["position_key"] *
                position
            )
        ) & 0xFF

        # stage 2

        value ^= (
            variant["key2"] +
            (
                variant["xor_position"] *
                position
            )
        ) & 0xFF

        # stage 3

        rotation = (
            variant["rotate"] +
            (position % 5)
        )

        value = rotate_left(
            value,
            rotation
        )

        # stage 4

        multiplier = (
            variant["multiplier"] +
            (2 * (position % 5))
        )

        value = (
            (
                value *
                multiplier
            ) +
            (
                variant["add_position"] *
                position
            ) +
            variant["add_constant"]
        ) & 0xFF

        # stage 5

        value = (
            value +
            previous
        ) & 0xFF

        previous = value

        encrypted.append(value)

    encoded = base64.urlsafe_b64encode(
        bytes(encrypted)
    ).decode("ascii").rstrip("=")

    return prefix + encoded


# #decrypt

def decrypt_text(text):

    prefix = None

    for possible_prefix in CIPHER_VARIANTS:

        if text.startswith(possible_prefix):

            prefix = possible_prefix

            break

    if prefix is None:
        return None

    variant = CIPHER_VARIANTS[prefix]

    encoded = text[len(prefix):]

    padding ="=" * (
        (4 - len(encoded) % 4) % 4
    )

    try:

        raw = base64.urlsafe_b64decode(
            encoded + padding
        )

    except Exception:

        return None

    encrypted = list(raw)

    values = []

    previous = 0

    # #reverse stage 5

    for value in encrypted:

        original_value = (
            value -
            previous
        ) & 0xFF

        values.append(original_value)

        previous = value

    decrypted = []

    for position, value in enumerate(values):

        # reverse stage 4

        multiplier = (
            variant["multiplier"] +
            (2 * (position % 5))
        )

        try:

            inverse = pow(
                multiplier,
                -1,
                256
            )

        except ValueError:

            return None

        value = (
            (
                value -
                (
                    variant["add_position"] *
                    position
                ) -
                variant["add_constant"]
            ) *
            inverse
        ) & 0xFF

        # reverse stage 3

        rotation = (
            variant["rotate"] +
            (position % 5)
        )

        value = rotate_right(
            value,
            rotation
        )

        # reverse stage 2

        value ^= (
            variant["key2"] +
            (
                variant["xor_position"] *
                position
            )
        ) & 0xFF

        # reverse stage 1

        value = (
            value -
            variant["key1"] -
            (
                variant["position_key"] *
                position
            )
        ) & 0xFF

        decrypted.append(value)

    try:

        return bytes(decrypted).decode("utf-8")

    except UnicodeDecodeError:

        return None


UNLOCK_CODE ="everybody wants to rule the world"
RESET_CODE ="reset puzzle"
CODES = {

   "nos ossos que aqui estamos pelos vossos esperamos": {
       "text":"You've found the first clue:\n\nWhere you now stand, seek words of Latin stone\nUpon this place, a secret waits alone\nLook up and find the message carved in bone\nAnd speak its meaning once the words are known",
       "unlocks": ["melior est dies mortis die nativitatis"]
    },

   "melior est dies mortis die nativitatis":{
       "text":"Sub palmā viridis fōns dēserta per arva clāret,\nFrīgida vallis habet dulcem relevāta ardōrem;\nMurmure dulcī aqua per saxa serēna sonāret,\nHīc viātor bibit et relinquit errorem.",
       "unlocks": []
    }
}
START_UNLOCKED = ["nos ossos que aqui estamos pelos vossos esperamos"]

# #commands allowed to use typo correction

TYPO_TOLERANT_COMMANDS = [
    "hello",
    "hi",
    "hey",
    "who am i",
    "date",
    "about",
    "cipher",
    "encrypt",
    "decrypt",
    "upper",
    "lower",
    "length",
    "reverse",
    "words",
    "chars",
    "trim",
    "title",
    "swap",
    "binary",
    "youtube",
    "wiki",
    "bg",
    "text",
    "btn",
    "input",
    "yt",
    "calc",
    "random",
    "translate",
    "mean",
    "median",
    "mode",
    "range",
    "sum",
    "count",
    "nth",
    "nthterm",
    "max",
    "help",
    "style",
    "python",
    "css",
    "qr",
    "weather",
    "graph",
    "play"
]

@app.route("/", methods=["GET","POST"])
def home():

    if request.method =="POST":

                
        # #prepare command

        original = request.form["code"].strip()

        
        # #open direct website links
        if original.lower().startswith(("https://", "http://")):
            return jsonify({
                "type": "url",
                "url": original
            })

        code = re.sub(r"[^a-z0-9: ]", "", original.lower().replace("{","").replace("}",""))
        compact_commands = [
            command for command in TYPO_TOLERANT_COMMANDS
            if len(command) >= 3
        ]
        already_valid = any(
            code.startswith(command)
            for command in TYPO_TOLERANT_COMMANDS
        )

        if not already_valid:
            command_match = re.match(
                r"^([a-z]+)(?=\s|$)",
                original,
                re.IGNORECASE
            )

            if command_match:
                typed_command = command_match.group(1).lower()

                if len(typed_command) >= 3:
                    matches = get_close_matches(
                        typed_command,
                        compact_commands,
                        n=1,
                        cutoff=0.65
                    )

                    if matches:
                        corrected_command = matches[0]

                        original = (
                            corrected_command
                            + original[len(typed_command):]
                        )

                        # Rebuild the normalised input after correction
                        code = re.sub(
                            r"[^a-z0-9: ]",
                            "",
                            original.lower()
                        )
        
        locked = request.form.get("locked") =="true"

        if locked and code == RESET_CODE.lower():
            return jsonify({
               "type":"reset"
            })

        elif locked and code == UNLOCK_CODE.lower():
            return jsonify({
               "type":"unlock"
            })

        elif code == " ":
            return jsonify({
                "type":"result",
                "text":" "
            })
        elif code == "crom strong on his mountain":
            return jsonify({
               "type":"lock"
            })

        elif code in ("hello", "hi", "hey"):
            return jsonify({
               "type":"result",
               "text":"Hello!"
            })
        
        elif code =="no one in the world ever gets what they want and that is beautiful":
            return jsonify({
               "type":"decrypt",
               "text":"everybody dies frustrated and sad\nand that is beautiful"
            })

        elif code == "8675309":
            return jsonify({
               "type":"result",
               "text":"Jenny, Jenny, here's my number:\n+447935307551\nNow I just need to make you mine..."
            })
        
        elif code in CODES:
            unlocked = request.form.get("unlocked","[]")
            unlocked = json.loads(unlocked)

            if code not in unlocked:
                search = original
                return jsonify({
                   "type":"url",
                   "url":"https://www.google.com/search?q=" + quote(search)
                })

            return jsonify({
               "type":"code",
               "text": CODES[code]["text"],
               "unlocks": CODES[code]["unlocks"]
            })
        
        # #secret commands

        elif code =="who am i":
            return jsonify({
              "type":"result",
              "text":"IDENTITY: UNKNOWN\nACCESS LEVEL: RESTRICTED\nSESSION: ACTIVE"
            })

        elif code =="date":
            current_time = datetime.now(
                ZoneInfo("Europe/London")
            )

            return jsonify({
              "type":"result",
               "text": current_time.strftime(
                   "DATE: %d/%m/%Y\nTIME: %H:%M:%S\nTIMEZONE: Europe/London"
                )
            })

        
        elif code == "about":
            html_version = request.form.get(
                "html_version",
                "0"
            )

            total_version = version + int(html_version)

            return jsonify({
                "type": "result",
                "text": (
                    "MASTER LOCK\n"
                    "VERSION: " + str(total_version) + "\n"
                    "STATUS: OPERATIONAL\n"
                    "INTERFACE: ACTIVE"
                )
            })
        # Maths commands

        elif code.split()[0] in [
            "mean",
            "median",
            "mode",
            "range",
            "sum",
            "count",
            "nth",
            "nthterm",
        ]:

            try:
                answer = calculate_maths(original)

                return jsonify({
                    "type": "result",
                    "text": str(answer)
                })
            except (ValueError, ZeroDivisionError) as error:

                return jsonify({
                    "type": "result",
                    "text": "Maths error: " + str(error)
                })
            
        # Calculator
        elif code.startswith("calc "):

            expression = original[5:].strip()

            try:
                answer = calculate_expression(expression)

                return jsonify({
                    "type": "result",
                    "text": str(answer)
                })

            except (ValueError, SyntaxError, ZeroDivisionError,
                    OverflowError) as error:

                return jsonify({
                    "type": "result",
                    "text": "Calculation error: " + str(error)
                })


        # Random tools

        elif code == "random coin":

            return jsonify({
                "type": "result",
                "text": random.choice(["Heads", "Tails"])
            })

        elif code == "random dice":

            return jsonify({
                "type": "result",
                "text": str(random.randint(1, 6))
            })

        elif code.startswith("random choice "):

            options_text = original[14:].strip()

            options = [
                option.strip()
                for option in options_text.split(",")
                if option.strip()
            ]

            if not options:
                return jsonify({
                    "type": "result",
                    "text": "Usage: random choice red, blue, green"
                })

            return jsonify({
                "type": "result",
                "text": random.choice(options)
            })

        elif code.startswith("random ") or code == "random":

            numbers = re.fullmatch(
                r"random\s+(-?\d+)\s+(?:to\s+)?(-?\d+)",
                original,
                re.IGNORECASE
            )

            if numbers:

                minimum = int(numbers.group(1))
                maximum = int(numbers.group(2))

                if minimum > maximum:
                    minimum, maximum = maximum, minimum

                return jsonify({
                    "type": "result",
                    "text": str(random.randint(minimum, maximum))
                })

            return jsonify({
                "type": "result",
                "text": (
                    "Random commands:\n"
                    "random 1 100\n"
                    "random coin\n"
                    "random dice\n"
                    "random choice red, blue, green"
                )
            })


        # Translation

        elif code.startswith("translate "):

            match = re.fullmatch(
                r"translate\s+(.+?)\s+to\s+([a-z -]+)",
                original,
                re.IGNORECASE
            )

            languages = {
                "english": "en",
                "french": "fr",
                "spanish": "es",
                "german": "de",
                "italian": "it",
                "portuguese": "pt",
                "dutch": "nl",
                "polish": "pl",
                "russian": "ru",
                "japanese": "ja",
                "chinese": "zh-CN",
                "korean": "ko",
                "arabic": "ar",
                "welsh": "cy",
                "latin": "la",
                "hindi": "hi",
                "greek": "el",
                "turkish": "tr",
                "swedish": "sv",
                "ukrainian": "uk",
            }

            if not match:
                return jsonify({
                    "type": "result",
                    "text": (
                        "Usage: translate hello to french"
                    )
                })

            text_to_translate = match.group(1).strip()
            language = match.group(2).strip().lower()

            language_code = languages.get(language)

            if not language_code:
                return jsonify({
                    "type": "result",
                    "text": (
                        "Unknown language. Try: French, Spanish, \nGerman, Welsh, Latin, Japanese or another \nsupported language."
                    )
                })

            translation_url = (
                "https://translate.google.com/?sl=auto&tl="
                + quote(language_code)
                + "&text="
                + quote(text_to_translate)
                + "&op=translate"
            )

            return jsonify({
                "type": "url",
                "url": translation_url
            })
        
                # #encryption commands
                
        elif any(
            original.startswith(prefix)
            for prefix in CIPHER_VARIANTS
        ):

            decrypted = decrypt_text(original)

            if decrypted is None:
                return jsonify({
                    "type": "result",
                    "text": "Invalid encryption code."
                })

            return jsonify({
                "type": "result",
                "text": decrypted
            })

        elif code.startswith("encrypt "):

            text = original[8:]

            return jsonify({
               "type":"result",
               "text": encrypt_text(text)
            })


        elif code.startswith("decrypt "):

            text = original[8:]

            decrypted = decrypt_text(text)

            if decrypted is None:
                return jsonify({
                   "type":"result",
                   "text":"Invalid encryption code."
                })

            return jsonify({
               "type":"result",
               "text": decrypted
            })


        # #cipher command

        elif code.startswith("cipher "):

            text = original[7:]
            if any(
                text.startswith(prefix)
                for prefix in CIPHER_VARIANTS
            ):

                decrypted = decrypt_text(text)

                if decrypted is None:

                    return jsonify({
                       "type":"result",
                       "text":"Invalid encryption code."
                    })

                return jsonify({
                   "type":"result",
                   "text": decrypted
                })

            return jsonify({
               "type":"result",
               "text": encrypt_text(text)
            })
        # #camera
        elif code == "camera":
            return jsonify({
               "type":"camera",
               "text":"Camera Active"
            })
        
        elif code.startswith("qr "):
            text = original[3:].strip()

            if not text:
                return jsonify({
                    "type": "result",
                    "text": "Please provide text or a URL to turn into a QR code."
                })
            return jsonify({
                "type": "qr",
                "text": text
            })
        elif code == "camera qr":
            return jsonify({
               "type":"camera qr",
               "text":"Camera Active"
            })
        elif code == "camera bar":
            return jsonify({
               "type":"camera bar",
               "text":"Camera Active"
            })
        elif code.startswith("photo"):
            return jsonify({
               "type":"photos",
               "text":"Camera Active"
            })
        # #text commands

        elif code.startswith("upper "):

            text = original[6:]

            return jsonify({
               "type":"result",
               "text": text.upper()
            })


        elif code.startswith("lower "):

            text = original[6:]

            return jsonify({
               "type":"result",
               "text": text.lower()
            })


        elif code.startswith("length "):

            text = original[7:]

            return jsonify({
               "type":"result",
               "text": str(len(text))
            })


        elif code.startswith("reverse "):

            text = original[8:]

            return jsonify({
               "type":"result",
               "text": text[::-1]
            })


        elif code.startswith("words "):

            text = original[6:]

            return jsonify({
               "type":"result",
               "text": str(len(text.split()))
            })


        elif code.startswith("chars "):

            text = original[6:]

            return jsonify({
               "type":"result",
               "text": str(len(text))
            })


        elif code.startswith("trim "):

            text = original[5:]

            return jsonify({
               "type":"result",
               "text": text.strip()
            })


        elif code.startswith("title "):

            text = original[6:]

            return jsonify({
               "type":"result",
               "text": text.title()
            })


        elif code.startswith("swap "):

            text = original[5:]

            return jsonify({
               "type":"result",
               "text": text.swapcase()
            })
        
        
        elif code.startswith("binary "):
            text = original[7:].strip()

            # Binary to text
            binary_text = text.replace(" ", "")

            if binary_text and all(bit in "01" for bit in binary_text):
                if len(binary_text) % 8 != 0:
                    return jsonify({
                        "type": "result",
                        "text": "Invalid binary: the number of bits must be divisible by 8."
                    })

                try:
                    decoded = bytes(
                        int(binary_text[i:i+8], 2)
                        for i in range(0, len(binary_text), 8)
                    ).decode("utf-8")

                    return jsonify({
                        "type": "result",
                        "text": decoded
                    })
                except (ValueError, UnicodeDecodeError):
                    return jsonify({
                        "type": "result",
                        "text": "Invalid binary or unsupported text encoding."
                    })

            # Text to binary
            binary = "".join(
                format(byte, "08b")
                for byte in text.encode("utf-8")
            )

            return jsonify({
                "type": "result",
                "text": binary
            })

        
        elif code.startswith("sort "):
            text = original[5:].strip()

            if not text:
                return jsonify({
                    "type": "result",
                    "text": "Please provide a list to sort."
                })

            # Split the list using commas or spaces
            items = [
                item.strip()
                for item in re.split(r"[,\s]+", text)
                if item.strip()
            ]

            # Sort numbers numerically
            try:
                numbers = [float(item) for item in items]

                numbers.sort()

                result = ", ".join(
                    str(int(n)) if n.is_integer() else str(n)
                    for n in numbers
                )

            # Otherwise sort alphabetically
            except ValueError:
                items.sort(key=str.casefold)
                result = ", ".join(items)

            return jsonify({
                "type": "result",
                "text": result
            })

        elif code.startswith("yt "):
            search = original[3:]
            return jsonify({
               "type":"url",
               "url":"https://www.youtube.com/results?search_query=" + quote(search)
            })
        elif code.startswith("youtube "):
            search = original[8:]
            return jsonify({
               "type":"url",
               "url":"https://www.youtube.com/results?search_query=" + quote(search)
            })

        elif code.startswith("startpage "):
            search = original[10:]
            return jsonify({
               "type":"url",
               "url":"https://www.startpage.com/sp/search?sc=a8mbuE7dTHEw7be6dlK4UDzyUn5QdqVb4ODUfz9WgPssushtzAgfGFuatzCa6KnFwG3MqZkGtyoMcBbTxbAiKgGRYBFIbdsTP&t=device&language=english&lui=english&segment=startpage.udog&abp=0&abd=0&abe=0&query=" + quote(search)
            })
        
        elif code.startswith("wiki "):
            search = original[5:]
            return jsonify({
               "type":"url",
               "url":"https://en.wikipedia.org/wiki/Special:Search?search=" + quote(search)
            })

        elif code.startswith("g "):
            search = original[2:]
            return jsonify({
               "type":"url",
               "url":"https://www.google.com/search?q=" + quote(search)
            })
        elif code.startswith("bg "):
            colour = get_colour(original[3:])
            if colour:
                return jsonify({
                   "type":"css",
                   "target":"bg",
                   "value": colour
                })
            return jsonify({
               "type":"result",
               "text":"Invalid background colour."
            })


        elif code.startswith("text "):
            colour = get_colour(original[5:])
            if colour:
                return jsonify({
                   "type":"css",
                   "target":"text",
                   "value": colour
                })
            return jsonify({
               "type":"result",
               "text":"Invalid text colour."
            })
        
        elif code.startswith("btn "):
            colour = get_colour(original[4:])
            if colour:
                return jsonify({
                   "type":"css",
                   "target":"btn",
                   "value": colour
                })

            return jsonify({
               "type":"result",
               "text":"Invalid button colour."
            })

        elif code.startswith("input "):
            colour = get_colour(original[6:])
            if colour:
                return jsonify({
                   "type":"css",
                   "target":"input",
                   "value": colour
                })

            return jsonify({
               "type":"result",
               "text":"Invalid input colour."
            })

        elif code.startswith("read "):
            text_to_read = original[5:].strip()

            if not text_to_read:
                return jsonify({
                    "type": "result",
                    "text": "Enter some text for me to read."
                })

            return jsonify({
                "type": "read",
                "text": text_to_read
            })
                # Game commands

        tic_tac_toe_match = re.fullmatch(
            r"play\s+tic[\s-]*tac[\s-]*toe(?:\s+([012]))?",
            code
        )

        if tic_tac_toe_match:
            players = tic_tac_toe_match.group(1)

            if players is None:
                players = 1
            else:
                players = int(players)

            return jsonify({
                "type": "game",
                "game": "tic-tac-toe",
                "players": players
            })
        
        # Max voice commands

        elif code in (
            "max mute",
            "max unmute",
            "max repeat",
            "max stop speaking",
            "max stop talking",
            "max stop"
        ):
            return jsonify({
                "type": "max_control",
                "command": code[4:]
            })

        # Max navigation commands

        elif re.match(
            r"^(?:max\s+)?(?:gochinese to|open|show me|take me to|navigate to|launch)\s+",
            code
        ):
            destination = re.sub(
                r"^(?:max\s+)?(?:go to|open|show me|take me to|navigate to|launch)\s+",
                "",
                original,
                flags=re.IGNORECASE
            ).strip()

            if not destination:
                return jsonify({
                    "type": "result",
                    "text": "Please specify where you want me to go."
                })

            sites = {
                "youtube": "https://www.youtube.com",
                "google": "https://www.google.com",
                "wikipedia": "https://en.wikipedia.org",
                "wiki": "https://en.wikipedia.org",
                "startpage": "https://www.startpage.com"
            }

            destination_key = destination.lower()

            if destination_key in sites:
                destination_url = sites[destination_key]
            else:
                destination_url = (
                    "https://www.google.com/search?q="
                    + quote(destination)
                )

            return jsonify({
                "type": "url",
                "url": destination_url
            })
        elif code.startswith("ai "):
            text = original[3:]
            return jsonify({
                "type": "ai",
                "text": ask_ai(text)
            })
        elif code == "help":        
            return jsonify({
                "type": "result",
                "text": """Use commands like:
            [about] for version and status
            [date] for system date and time
            [ai _] to ask the AI a query
            [translate _] to translate to a language
            [yt _] to open YouTube
            [g _] to open Google
            [wiki _] to open Wikipedia
            [upper _] to change the text to UPPERCASE
            [lower _] to change the text to lowercase
            [length _] to get the length of a string with spaces
            [reverse _] to reverse the characters in a string
            [words _] to get the words in a string
            [chars _] to get the NON-space characters in a string
            [title _] To Capitalize The First Letter Of Every Word
            [swap _] to swap capitalization: Ab -> aB
            [binary _] to convert to/from UTF-8
            [random {1 5}] to get a random choice 1-5
            [random choice {a b c}] to get a random choice a, b or c
            [bg {color}] to change the color of the background
            [text {color}] to change the color of the text
            [btn {color}] to change the color of the buttons
            [style] to see the preset styles
            [sort {list,2,3,etc}] to sort a sequence alphabetically
            [mean {list,2,3,etc}] to get the mean of a sequence
            [median {list,2,3,etc}] to get the median of a sequence
            [mode {list,2,3,etc}] to get the mode of a sequence
            [range {list,2,3,etc}] to get the range of a sequence
            [sum {list,2,3,etc}] to get the sum of a sequence
            [nth {list,2,3,etc}] to get the nth term of a sequence
            [calc {a+-/*b}] to calculate a result of an equation
            [camera] to access the camera
            [photos] to access saved photos
            [qr _] to generate a QR code from text or a URL
            """
            })

        
        elif code == "style" or code.startswith("style "):
            return jsonify({
                "type": "style",
                "name": code[5:].strip()
            })
                # #python command

        elif original.lower().startswith("python "):
            python_code = original[7:].strip()
            python_session = request.form.get("python_session", "")
            result = run_python_command(
                python_code,
                python_session
            )
            return jsonify({
                "type": "result",
                "text": result
            })
        
        elif original.lower().startswith("css "):
            css_code = original[4:].strip()
            return jsonify({
                "type": "css",
                "code": css_code,
                "result": "CSS activated."
            })
        else:
            search = original
            return jsonify({
               "type":"url",
               "url":"https://www.google.com/search?q=" + quote(search)
            })

    return render_template("index.html", commands=TYPO_TOLERANT_COMMANDS)


if __name__ == "__main__":
    app.run()
