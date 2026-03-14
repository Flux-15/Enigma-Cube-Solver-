import tkinter as tk
from tkinter import ttk, font, messagebox
from PIL import Image, ImageTk
import serial
import serial.tools.list_ports
from collections import Counter
import kociemba
import threading
import time
import cv2
import numpy as np

# --- Configuration ---
COLORS = {
    'white': '#FFFFFF', 'yellow': '#FFD700', 'green': '#009B48',
    'blue': '#0046AD', 'orange': '#FF5800', 'red': '#B71234',
    'unknown': '#404040' # Added for undetected stickers
}
COLOR_NAMES = ['white', 'yellow', 'green', 'blue', 'orange', 'red']
APP_BG = '#2E2E3A'
CANVAS_BG = '#1E1E28'
CONTROL_BG = '#252530'
TEXT_COLOR = '#E0E0E0'
HIGHLIGHT_COLOR = '#4A4A5A'
SUCCESS_COLOR = '#00E676'
ERROR_COLOR = '#FF5252'
BRAND_COLOR = '#9C27B0'


# --- Core Cube Logic ---
class CubeModel:
    def __init__(self):
        self.reset()

    def reset(self):
        # Standard cube face coloring
        self.state = {
            'U': ['white'] * 9, 'D': ['yellow'] * 9, 'F': ['green'] * 9,
            'B': ['blue'] * 9, 'L': ['orange'] * 9, 'R': ['red'] * 9
        }

    def validate(self):
        all_stickers = [c for face in self.state.values() for c in face]
        counts = Counter(all_stickers)
        for color in COLOR_NAMES:
            if counts[color] != 9:
                return f"Validation Error: '{color.capitalize()}' has {counts[color]} stickers (should be 9)."
        return None

    def solve(self):
        error = self.validate()
        if error:
            return error, False

        # Kociemba solver requires a specific face order: U, R, F, D, L, B
        color_map = {'white': 'U', 'yellow': 'D', 'green': 'F', 'blue': 'B', 'orange': 'L', 'red': 'R'}
        try:
            order = ['U', 'R', 'F', 'D', 'L', 'B']
            cube_string = "".join(color_map[self.state[face][i]] for face in order for i in range(9))
            solution = kociemba.solve(cube_string)
            return solution, True
        except ValueError:
            return "Impossible Scramble: This cube configuration cannot be solved.", False
        except Exception as e:
            return f"An unexpected error occurred during solving: {e}", False

# --- Serial Communication Manager ---
class SerialManager:
    def __init__(self, on_status_change):
        self.ser = None
        self.on_status_change = on_status_change

    def get_ports(self):
        return [port.device for port in serial.tools.list_ports.comports()]

    def connect(self, port, baudrate=115200):
        try:
            self.ser = serial.Serial(port, baudrate, timeout=1)
            time.sleep(2) # Wait for microcontroller (like ESP32) to initialize
            self.on_status_change(f"Connected to {port}", SUCCESS_COLOR)
            return True
        except serial.SerialException as e:
            self.on_status_change(f"Failed to connect: {e}", ERROR_COLOR)
            return False

    def disconnect(self):
        if self.ser and self.ser.is_open:
            self.ser.close()
            self.on_status_change("Disconnected", TEXT_COLOR)

    def send_solution(self, solution_string, on_progress):
        if not (self.ser and self.ser.is_open):
            self.on_status_change("Not connected. Cannot send.", ERROR_COLOR)
            return

        def task():
            moves = solution_string.split()
            total_moves = len(moves)
            for i, move in enumerate(moves):
                try:
                    self.ser.write((move + '\n').encode('utf-8'))
                    on_progress(f"Sent move {i+1}/{total_moves}: {move}", (i+1)/total_moves)
                    # A small delay can help the robot keep up
                    time.sleep(0.1) 
                except serial.SerialException as e:
                    self.on_status_change(f"Serial Error: {e}", ERROR_COLOR)
                    break
            else: # This block runs if the loop completes without a 'break'
                 on_progress(f"Solution sent successfully!", 1.0)
        
        threading.Thread(target=task, daemon=True).start()

# --- Camera Scanner Window (Corrected & Optimized with Calibration) ---
class CameraScannerWindow(tk.Toplevel):
    def __init__(self, parent, on_scan_complete):
        super().__init__(parent)
        self.title("Camera Scanner")
        self.geometry("800x700") # Increased height for calibration UI
        self.configure(bg=APP_BG)
        self.on_scan_complete = on_scan_complete
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind("<Key>", self.on_key_press) # Bind keypress events

        # --- State Variables for Calibration and Scanning ---
        self.color_ranges = {} # Will be populated by calibration
        self.is_calibrating = True
        self.calibration_index = 0
        self.calibration_order = COLOR_NAMES
        self.detected_center_hsv = None

        self.cap = cv2.VideoCapture(0)
        self.scanned_faces = {}
        self.current_face_index = 0
        self.face_scan_order = ['U', 'L', 'F', 'R', 'B', 'D']
        self.detected_colors = ['unknown'] * 9

        # --- Widgets ---
        self.video_label = tk.Label(self)
        self.video_label.pack(pady=10)
        self.status_label = tk.Label(self, text="", font=("Segoe UI", 14, "bold"), fg=TEXT_COLOR, bg=APP_BG)
        self.status_label.pack(pady=5)
        
        # --- Calibration Display ---
        self.calib_display_frame = tk.Frame(self, bg=APP_BG)
        self.calib_display_frame.pack(pady=10)
        self.calib_widgets = {}
        for color in self.calibration_order:
            frame = tk.Frame(self.calib_display_frame, bg=APP_BG)
            frame.pack(side=tk.LEFT, padx=10)
            swatch = tk.Canvas(frame, width=30, height=30, bg=COLORS[color], highlightthickness=2, highlightbackground=HIGHLIGHT_COLOR)
            swatch.pack()
            label = tk.Label(frame, text="Not Calibrated", font=("Segoe UI", 8), bg=APP_BG, fg=ERROR_COLOR)
            label.pack()
            self.calib_widgets[color] = {'swatch': swatch, 'label': label}

        # --- Control Buttons ---
        control_frame = tk.Frame(self, bg=APP_BG)
        control_frame.pack(pady=10)
        self.capture_btn = ttk.Button(control_frame, text="Capture Face", command=self.capture_face, state="disabled")
        self.capture_btn.pack(side=tk.LEFT, padx=10)
        self.apply_btn = ttk.Button(control_frame, text="Apply to Solver", command=self.apply_and_close, state="disabled")
        self.apply_btn.pack(side=tk.LEFT, padx=10)

        self.update_status_prompt()
        self.update_frame()

    def on_key_press(self, event):
        if self.is_calibrating and event.char.lower() == 'c':
            self.calibrate_current_color()

    def calibrate_current_color(self):
        if self.detected_center_hsv is None:
            return
        
        color_to_calibrate = self.calibration_order[self.calibration_index]
        h, s, v = self.detected_center_hsv
        
        # Define a tolerant range around the detected HSV value
        h_margin = 10
        s_margin = 70 # Increased saturation margin for better tolerance
        v_margin = 70 # Increased value margin for better tolerance
        s_min = 60  # Lowered minimum saturation
        v_min = 60  # Lowered minimum value

        # CRASH FIX: Ensure calculations don't underflow uint8 (go below 0)
        # and explicitly set dtype to np.uint8 to match cv2.inRange expectations.
        # Handle Hue wrap-around for red
        if h < h_margin:
            lower1 = np.array([0, max(s_min, s - s_margin), max(v_min, v - v_margin)], dtype=np.uint8)
            upper1 = np.array([h + h_margin, 255, 255], dtype=np.uint8)
            lower2 = np.array([180 - h_margin, max(s_min, s - s_margin), max(v_min, v - v_margin)], dtype=np.uint8)
            upper2 = np.array([180, 255, 255], dtype=np.uint8)
            self.color_ranges[color_to_calibrate] = [(lower1, upper1), (lower2, upper2)]
        else:
            lower = np.array([max(0, h - h_margin), max(s_min, s - s_margin), max(v_min, v - v_margin)], dtype=np.uint8)
            upper = np.array([min(180, h + h_margin), 255, 255], dtype=np.uint8)
            self.color_ranges[color_to_calibrate] = [(lower, upper)]
        
        # Update UI to show calibration status
        self.calib_widgets[color_to_calibrate]['label'].config(text="Calibrated!", fg=SUCCESS_COLOR)
        self.calib_widgets[color_to_calibrate]['swatch'].config(highlightbackground=SUCCESS_COLOR)

        self.calibration_index += 1
        if self.calibration_index >= len(self.calibration_order):
            self.is_calibrating = False
            self.capture_btn.config(state="normal")
            self.calib_display_frame.pack_forget() 
        self.update_status_prompt()

    def get_color_name(self, hsv):
        if self.is_calibrating: return 'unknown'
        pixel = np.uint8([[hsv]])
        for color_name, hsv_ranges in self.color_ranges.items():
            for lower, upper in hsv_ranges:
                if cv2.inRange(pixel, lower, upper).any():
                    return color_name
        return 'unknown'

    def update_frame(self):
        ret, frame = self.cap.read()
        if not ret:
            self.status_label.config(text="Error: Cannot read from camera.", fg=ERROR_COLOR)
            return

        frame = cv2.flip(frame, 1)
        h, w, _ = frame.shape
        
        grid_size = 200
        sticker_size = grid_size // 3
        start_x = (w - grid_size) // 2
        start_y = (h - grid_size) // 2

        # Draw the 3x3 grid
        for i in range(9):
            row, col = i // 3, i % 3
            x1, y1 = start_x + col * sticker_size, start_y + row * sticker_size
            x2, y2 = x1 + sticker_size, y1 + sticker_size
            # Highlight center square during calibration
            line_color = (0, 255, 0) if (self.is_calibrating and i == 4) else (255, 255, 255)
            cv2.rectangle(frame, (x1, y1), (x2, y2), line_color, 2)
        
        # Detect and store the color of the center square (for calibration)
        center_x1, center_y1 = start_x + sticker_size, start_y + sticker_size
        center_cx, center_cy = center_x1 + sticker_size // 2, center_y1 + sticker_size // 2
        sample_area = frame[center_cy - 8:center_cy + 8, center_cx - 8:center_cx + 8]
        if sample_area.size > 0:
            avg_bgr = np.mean(sample_area, axis=(0, 1))
            self.detected_center_hsv = cv2.cvtColor(np.uint8([[avg_bgr]]), cv2.COLOR_BGR2HSV)[0][0]

        # If not calibrating, detect all 9 sticker colors
        if not self.is_calibrating:
            temp_detected = ['unknown'] * 9
            for i in range(9):
                row, col = i // 3, i % 3
                x1, y1 = start_x + col * sticker_size, start_y + row * sticker_size
                cx, cy = x1 + sticker_size // 2, y1 + sticker_size // 2
                sample = frame[cy - 8:cy + 8, cx - 8:cx + 8]
                if sample.size > 0:
                    avg_bgr = np.mean(sample, axis=(0, 1))
                    hsv_color = cv2.cvtColor(np.uint8([[avg_bgr]]), cv2.COLOR_BGR2HSV)[0][0]
                    color_name = self.get_color_name(hsv_color)
                    temp_detected[i] = color_name
                    if color_name != 'unknown':
                        hex_color = COLORS[color_name].lstrip('#')
                        bgr_color = tuple(int(hex_color[i:i+2], 16) for i in (4, 2, 0))
                        cv2.circle(frame, (cx, cy), 12, bgr_color, -1)
            self.detected_colors = temp_detected
        
        img = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(img)
        img_tk = ImageTk.PhotoImage(image=img)
        self.video_label.imgtk = img_tk
        self.video_label.configure(image=img_tk)
        
        self.after(40, self.update_frame)

    def update_status_prompt(self):
        if self.is_calibrating:
            if self.calibration_index < len(self.calibration_order):
                color = self.calibration_order[self.calibration_index].upper()
                self.status_label.config(text=f"CALIBRATION: Show the CENTER of the {color} face and press 'C'")
        else:
            face_key = self.face_scan_order[self.current_face_index]
            face_name = {'U':'Up (White)', 'L':'Left (Orange)', 'F':'Front (Green)', 'R':'Right (Red)', 'B':'Back (Blue)', 'D':'Down (Yellow)'}[face_key]
            self.status_label.config(text=f"SCANNING: Show the {face_name} face to the camera")

    def capture_face(self):
        if 'unknown' in self.detected_colors:
            messagebox.showwarning("Detection Error", "Could not detect all 9 sticker colors. Check lighting and try again.")
            return

        face_key = self.face_scan_order[self.current_face_index]
        self.scanned_faces[face_key] = list(self.detected_colors)
        
        self.current_face_index += 1
        if self.current_face_index < len(self.face_scan_order):
            self.update_status_prompt()
        else:
            self.status_label.config(text="All faces scanned! Click 'Apply to Solver'.", fg=SUCCESS_COLOR)
            self.capture_btn.config(state="disabled")
            self.apply_btn.config(state="normal")

    def apply_and_close(self):
        self.on_scan_complete(self.scanned_faces)
        self.on_close()

    def on_close(self):
        if self.cap.isOpened():
            self.cap.release()
        self.destroy()

# --- Main GUI Application ---
class EnigmaCubeSolverApp:
    def __init__(self, root):
        self.root = root
        self.cube_model = CubeModel()
        self.serial_manager = SerialManager(self.update_serial_status)
        self.polygons = {}
        self.polygon_map = {} 
        self.flat_stickers = {} 
        self.selected_sticker_id = None
        
        self.setup_styles()
        self.create_widgets()
        self.update_views()
        self.update_com_ports()

    def setup_styles(self):
        self.root.title("Enigma Cube Solver")
        self.root.geometry("1000x850")
        self.root.configure(bg=APP_BG)
        self.root.resizable(False, False)

        self.font_title = font.Font(family="Segoe UI", size=20, weight="bold")
        self.font_header = font.Font(family="Segoe UI", size=12, weight="bold")
        self.font_body = font.Font(family="Segoe UI", size=10)
        self.font_status = font.Font(family="Consolas", size=10)

        style = ttk.Style()
        style.theme_use('clam')
        style.configure("TFrame", background=CONTROL_BG)
        style.configure("TLabel", background=CONTROL_BG, foreground=TEXT_COLOR, font=self.font_body)
        style.configure("TButton", font=self.font_body, background=HIGHLIGHT_COLOR, foreground=TEXT_COLOR, borderwidth=0)
        style.map("TButton", background=[('active', BRAND_COLOR)])
        style.configure("Header.TLabel", font=self.font_header)
        style.configure("TCombobox", fieldbackground=HIGHLIGHT_COLOR, background=HIGHLIGHT_COLOR, foreground=TEXT_COLOR)
        
    def create_widgets(self):
        left_frame = tk.Frame(self.root, bg=CANVAS_BG)
        left_frame.place(relx=0, rely=0, relwidth=0.6, relheight=1)

        title_label = tk.Label(left_frame, text="ENIGMA CUBE SOLVER", font=self.font_title, fg=BRAND_COLOR, bg=CANVAS_BG)
        title_label.pack(pady=(20, 10))

        self.canvas = tk.Canvas(left_frame, width=500, height=350, bg=CANVAS_BG, highlightthickness=0)
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_canvas_click)

        self.create_color_palette(left_frame)
        self.create_2d_view(left_frame)

        right_frame = ttk.Frame(self.root, padding=20)
        right_frame.place(relx=0.6, rely=0, relwidth=0.4, relheight=1)
        
        self.create_instructions_panel(right_frame)
        self.create_serial_panel(right_frame)
        self.create_action_panel(right_frame)

    def create_color_palette(self, parent):
        palette_frame = tk.Frame(parent, bg=CANVAS_BG)
        palette_frame.pack(pady=15)
        for color_name in COLOR_NAMES:
            color_canvas = tk.Canvas(palette_frame, width=40, height=40, bg=CANVAS_BG, highlightthickness=2, highlightbackground=CANVAS_BG)
            color_canvas.pack(side=tk.LEFT, padx=5)
            color_canvas.create_oval(5, 5, 35, 35, fill=COLORS[color_name], outline=COLORS[color_name], tags="palette_color")
            color_canvas.bind("<Button-1>", lambda e, c=color_name: self.on_color_select(c))
            self.add_tooltip(color_canvas, f"Select {color_name}")

    def create_2d_view(self, parent):
        view_2d_frame = tk.Frame(parent, bg=CANVAS_BG)
        view_2d_frame.pack(pady=15)
        face_positions = {'U': (0, 1), 'L': (1, 0), 'F': (1, 1), 'R': (1, 2), 'B': (1, 3), 'D': (2, 1)}
        for face_key, (grid_row, grid_col) in face_positions.items():
            face_frame = tk.Frame(view_2d_frame, bg='#333333', bd=1)
            face_frame.grid(row=grid_row, column=grid_col, padx=2, pady=2)
            for i in range(9):
                sticker_id = (face_key, i)
                sticker = tk.Frame(face_frame, width=25, height=25, bg='grey', bd=1, relief=tk.SUNKEN)
                sticker.grid(row=i//3, column=i%3)
                if i == 4:
                    center_label = tk.Label(sticker, text=face_key, font=("Segoe UI", 8, "bold"), fg=APP_BG)
                    center_label.place(relx=0.5, rely=0.5, anchor='center')
                else:
                    sticker.bind("<Button-1>", lambda e, sid=sticker_id: self.on_sticker_click(sid))
                self.flat_stickers[sticker_id] = sticker

    def create_instructions_panel(self, parent):
        instr_frame = ttk.Frame(parent, padding=10)
        instr_frame.pack(fill=tk.X, pady=(0, 20))
        ttk.Label(instr_frame, text="Instructions", style="Header.TLabel").pack(anchor="w")
        instructions_text = "1. Use 3D/2D view to input colors, or use camera.\n" \
                            "2. Connect to your ESP32 robot via COM port.\n" \
                            "3. Click 'Solve & Send to Robot'."
        ttk.Label(instr_frame, text=instructions_text, wraplength=320, justify=tk.LEFT).pack(anchor="w", pady=5)

    def create_serial_panel(self, parent):
        serial_frame = ttk.Frame(parent, padding=10)
        serial_frame.pack(fill=tk.X, pady=(0, 20))
        ttk.Label(serial_frame, text="Robot Connection (ESP32)", style="Header.TLabel").pack(anchor="w", pady=(0, 10))
        port_frame = ttk.Frame(serial_frame)
        port_frame.pack(fill=tk.X)
        ttk.Label(port_frame, text="COM Port:").pack(side=tk.LEFT, padx=(0, 10))
        self.com_port_var = tk.StringVar()
        self.com_port_menu = ttk.Combobox(port_frame, textvariable=self.com_port_var, width=10, state="readonly")
        self.com_port_menu.pack(side=tk.LEFT, expand=True, fill=tk.X)
        refresh_btn = ttk.Button(port_frame, text="🔄", command=self.update_com_ports, width=3)
        refresh_btn.pack(side=tk.LEFT, padx=5)
        self.add_tooltip(refresh_btn, "Refresh COM port list")
        self.connect_btn = ttk.Button(serial_frame, text="Connect", command=self.toggle_connection, width=12)
        self.connect_btn.pack(pady=10)
        self.serial_status_label = ttk.Label(serial_frame, text="Disconnected", font=self.font_status, anchor="center")
        self.serial_status_label.pack(fill=tk.X)

    def create_action_panel(self, parent):
        action_frame = ttk.Frame(parent)
        action_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        scan_btn = ttk.Button(action_frame, text="Scan with Camera", command=self.open_camera_scanner)
        scan_btn.pack(pady=10, fill=tk.X)
        solve_btn = ttk.Button(action_frame, text="Solve & Display Only", command=self.solve_and_display)
        solve_btn.pack(pady=5, fill=tk.X)
        self.send_btn = ttk.Button(action_frame, text="Solve & Send to Robot", command=self.solve_and_send, state="disabled")
        self.send_btn.pack(pady=5, fill=tk.X)
        reset_btn = ttk.Button(action_frame, text="Reset Cube", command=self.reset_cube)
        reset_btn.pack(pady=5, fill=tk.X)
        self.solution_progress = ttk.Progressbar(action_frame, orient="horizontal", length=300, mode="determinate")
        self.solution_progress.pack(pady=10, fill=tk.X)
        self.solution_label = ttk.Label(action_frame, text="Solution will appear here.", wraplength=320, justify=tk.LEFT, font=self.font_status)
        self.solution_label.pack(pady=10, fill=tk.BOTH, expand=True)

    def open_camera_scanner(self):
        scanner = CameraScannerWindow(self.root, self.apply_scanned_state)
        scanner.grab_set()

    def apply_scanned_state(self, state):
        self.cube_model.state = state
        self.update_views()
        messagebox.showinfo("Scan Complete", "Cube state updated from camera scan.")

    def update_views(self):
        self.canvas.delete("all")
        self.polygons.clear()
        self.polygon_map.clear()
        
        # Main View (Front-Top-Left)
        self.draw_iso_cube(150, 175, {'U': 'up', 'L': 'left', 'F': 'front'})
        
        # Back View (Back-Bottom-Right)
        self.draw_iso_cube(350, 175, {'D': 'down', 'B': 'back', 'R': 'right'})
        
        self.update_2d_view()
        if self.selected_sticker_id:
            self.highlight_sticker(self.selected_sticker_id)

    def draw_iso_cube(self, center_x, center_y, faces_config):
        size = 25 # Slightly smaller to fit two cubes
        
        # Define the 2D vectors for the isometric projection
        vec_x = np.array([np.sqrt(3)/2, -0.5]) * size
        vec_y = np.array([-np.sqrt(3)/2, -0.5]) * size
        vec_z = np.array([0, 1]) * size

        # Configuration for each face type
        configs = {
            'up': (vec_x, vec_y, vec_z * -1.5),
            'down': (vec_x, vec_y, vec_z * 1.5),
            'front': (vec_x, vec_z, vec_y * -1.5),
            'back': (vec_x, vec_z, vec_y * 1.5),
            'left': (vec_y, vec_z, vec_x * -1.5),
            'right': (vec_y, vec_z, vec_x * 1.5)
        }

        for face_key, config_type in faces_config.items():
            v1, v2, offset = configs[config_type]
            for i in range(9):
                ix, iy = (i % 3) - 1, (i // 3) - 1
                center_pos = np.array([center_x, center_y]) + (ix * v1) + (iy * v2) + offset
                p1, p2, p3, p4 = center_pos-v1/2-v2/2, center_pos+v1/2-v2/2, center_pos+v1/2+v2/2, center_pos-v1/2+v2/2
                color = COLORS[self.cube_model.state[face_key][i]]
                tag = f"{face_key}-{i}"
                poly = self.canvas.create_polygon(p1[0], p1[1], p2[0], p2[1], p3[0], p3[1], p4[0], p4[1],
                    fill=color, outline=CANVAS_BG, width=2, tags=tag)
                self.polygons[poly] = (face_key, i)
                self.polygon_map[(face_key, i)] = poly

    def update_2d_view(self):
        for sticker_id, widget in self.flat_stickers.items():
            face, index = sticker_id
            color = COLORS[self.cube_model.state[face][index]]
            widget.config(bg=color)
            if index == 4:
                for child in widget.winfo_children():
                    child.config(bg=color)

    def on_canvas_click(self, event):
        item = self.canvas.find_closest(event.x, event.y)
        if item and item[0] in self.polygons:
            sticker_id = self.polygons[item[0]]
            if sticker_id[1] != 4:
                self.on_sticker_click(sticker_id)

    def on_sticker_click(self, sticker_id):
        if self.selected_sticker_id:
            self.unhighlight_sticker(self.selected_sticker_id)
        self.selected_sticker_id = sticker_id
        self.highlight_sticker(sticker_id)

    def highlight_sticker(self, sticker_id):
        self.flat_stickers[sticker_id].config(relief=tk.RAISED, bd=2)
        if sticker_id in self.polygon_map:
            poly_id = self.polygon_map[sticker_id]
            self.canvas.itemconfig(poly_id, outline=BRAND_COLOR, width=4)

    def unhighlight_sticker(self, sticker_id):
        self.flat_stickers[sticker_id].config(relief=tk.SUNKEN, bd=1)
        if sticker_id in self.polygon_map:
            poly_id = self.polygon_map[sticker_id]
            self.canvas.itemconfig(poly_id, outline=CANVAS_BG, width=3)

    def on_color_select(self, color_name):
        if self.selected_sticker_id:
            face, index = self.selected_sticker_id
            self.cube_model.state[face][index] = color_name
            self.unhighlight_sticker(self.selected_sticker_id)
            self.selected_sticker_id = None
            self.update_views()
            self.solution_label.config(text="Solution will appear here.", foreground=TEXT_COLOR)

    def update_com_ports(self):
        ports = self.serial_manager.get_ports()
        self.com_port_menu['values'] = ports if ports else [""]
        if ports:
            self.com_port_var.set(ports[0])
        else:
            self.com_port_var.set("No ports found")

    def toggle_connection(self):
        if self.serial_manager.ser and self.serial_manager.ser.is_open:
            self.serial_manager.disconnect()
            self.connect_btn.config(text="Connect")
            self.send_btn.config(state="disabled")
        else:
            port = self.com_port_var.get()
            if port and "No ports" not in port:
                if self.serial_manager.connect(port):
                    self.connect_btn.config(text="Disconnect")
                    self.send_btn.config(state="normal")
            else:
                self.update_serial_status("No COM port selected.", ERROR_COLOR)

    def update_serial_status(self, message, color):
        self.serial_status_label.config(text=message, foreground=color)

    def solve_and_display(self):
        solution, success = self.cube_model.solve()
        if success:
            self.solution_label.config(text=f"Solution:\n{solution}", foreground=SUCCESS_COLOR)
        else:
            self.solution_label.config(text=solution, foreground=ERROR_COLOR)
        return solution, success
    
    def solve_and_send(self):
        self.solution_progress['value'] = 0
        self.root.update_idletasks()
        solution, success = self.solve_and_display()
        if success:
            self.serial_manager.send_solution(solution, self.update_send_progress)

    def update_send_progress(self, message, progress_value):
        self.solution_label.config(text=message, foreground=TEXT_COLOR)
        self.solution_progress['value'] = progress_value * 100
        if progress_value >= 1.0:
            self.solution_label.config(foreground=SUCCESS_COLOR)

    def reset_cube(self):
        if self.selected_sticker_id:
            self.unhighlight_sticker(self.selected_sticker_id)
            self.selected_sticker_id = None
        self.cube_model.reset()
        self.update_views()
        self.solution_label.config(text="Cube has been reset.", foreground=TEXT_COLOR)
        self.solution_progress['value'] = 0
    
    def add_tooltip(self, widget, text):
        tooltip = Tooltip(widget, text)
        # Pass the event object to the showtip method
        widget.bind("<Enter>", tooltip.showtip)
        widget.bind("<Leave>", tooltip.hidetip)

# CRASH FIX: Rewrote the Tooltip class to be more robust
class Tooltip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tipwindow = None

    def showtip(self, event=None):
        self.hidetip()
        # Get coordinates from the event, which is more reliable than bbox
        if event:
            x = event.x_root + 15
            y = event.y_root + 10
            
            self.tipwindow = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(1)
            tw.wm_geometry(f"+{x}+{y}")
            label = tk.Label(tw, text=self.text, justify=tk.LEFT,
                             background="#FFFFD9", relief=tk.SOLID, borderwidth=1,
                             font=("tahoma", "8", "normal"))
            label.pack(ipadx=1)

    def hidetip(self, event=None):
        tw = self.tipwindow
        self.tipwindow = None
        if tw:
            tw.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = EnigmaCubeSolverApp(root)
    root.mainloop()
    