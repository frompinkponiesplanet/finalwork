from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
import json
import csv
import os
import uuid


class SimpleRESTHandler(BaseHTTPRequestHandler):
    tasks_manager = None

    def _read_json_body(self):
        length = int(self.headers.get('Content-Length', 0))
        raw = self.rfile.read(length) if length > 0 else b""
        if not raw:
            return None
        try:
            return json.loads(raw)
        except:
            return None

    def _send_json(self, data, status=200):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _error(self, status, msg):
        self._send_json({"error": msg}, status=status)

    def do_POST(self):
        parsed = urlparse(self.path)

        if parsed.path.startswith("/tasks/") and parsed.path.endswith("/complete"):
            path_parts = parsed.path.split('/')
            if len(path_parts) == 4:
                task_id = path_parts[2]
                self.complete_task(task_id)
            else:
                self._error(400, "Invalid path format")
        elif parsed.path == "/tasks":
            self.make_task()
        else:
            self._error(404, "Not found")

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/tasks":
            self.get_tasks()
        else:
            self._error(404, "Not found")

    def complete_task(self, task_id):
        if self.tasks_manager.complete_task(task_id):
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            self._error(404, "Task not found")

    def make_task(self):
        data = self._read_json_body()

        if not data or 'title' not in data or 'priority' not in data:
            self._error(400, "Missing required fields: title and priority")
            return

        task = self.tasks_manager.create_task(
            title=data['title'],
            priority=data['priority']
        )

        if task:
            self._send_json(task, status=201)
        else:
            self._error(500, "Failed to create task")

    def get_tasks(self):
        tasks = self.tasks_manager.get_all_tasks()
        self._send_json(tasks)


class CSVStorage:
    def __init__(self, filename="tasks.txt"):
        self.filename = filename

    def read_all(self):
        try:
            with open(self.filename, 'r', newline='') as f:
                reader = csv.DictReader(f)
                tasks = []
                for row in reader:
                    if 'isDone' in row:
                        row['isDone'] = row['isDone'].lower() == 'true'
                    tasks.append(row)
                return tasks
        except FileNotFoundError:
            return []
        except:
            return []

    def append(self, record):
        file_exists = os.path.exists(self.filename)

        if not file_exists:
            with open(self.filename, 'w', newline='') as f:
                fieldnames = list(record.keys())
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerow(record)
        else:
            with open(self.filename, 'r', newline='') as f:
                first_line = f.readline()
                fieldnames = first_line.strip().split(',')

            missing_fields = [k for k in record.keys() if k not in fieldnames]

            if missing_fields:
                self._append_with_new_fields(record, missing_fields)
            else:
                with open(self.filename, 'a', newline='') as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writerow(record)

    def _append_with_new_fields(self, record, new_fields):
        records = self.read_all()
        records.append(record)

        with open(self.filename, 'r', newline='') as f:
            reader = csv.reader(f)
            old_fieldnames = next(reader)

        all_fieldnames = old_fieldnames + new_fields

        with open(self.filename, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=all_fieldnames)
            writer.writeheader()
            writer.writerows(records)

    def save_all(self, data):
        if not data:
            if os.path.exists(self.filename):
                os.remove(self.filename)
            return

        fieldnames = list(data[0].keys())

        with open(self.filename, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)


class Tasks:
    def __init__(self, storage):
        self.storage = storage

    def create_task(self, title, priority):

        task_id = str(uuid.uuid4())[:8]  # Берем первые 8 символов UUID

        task = {
            'id': task_id,
            'title': title,
            'priority': priority,
            'isDone': False
        }

        self.storage.append(task)

        return task

    def get_all_tasks(self):
        return self.storage.read_all()

    def complete_task(self, task_id):
        tasks = self.storage.read_all()

        task_found = False
        for task in tasks:
            if task.get('id') == task_id:
                task['isDone'] = True
                task_found = True
                break

        if task_found:
            self.storage.save_all(tasks)
            return True

        return False


def run(host="127.0.0.1", port=8000):
    print(f"Serving on http://{host}:{port}")

    tasks_storage = CSVStorage()
    tasks_manager = Tasks(tasks_storage)

    class HandlerWithTasks(SimpleRESTHandler):
        def __init__(self, *args, **kwargs):
            self.tasks_manager = tasks_manager
            super().__init__(*args, **kwargs)

    server = HTTPServer((host, port), HandlerWithTasks)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Shutting down...")
        server.server_close()


if __name__ == "__main__":
    run()
