import pymem
import struct
import math
import time
import pygame
import keyboard
import win32gui
import win32con
import win32api

class Globals:
    IS_PLAYING = False
    OVERLAY_VISIBLE = True
    ESP_ENABLED = True
    SHOW_BONES = True
    SHOW_BOX = True
    SHOW_LINE = True
    SHOW_HEAD = True
    VERTICAL_OFFSET = 0.0

def make_window_transparent(hwnd):
    try:
        ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        ex_style = ex_style | win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_TOPMOST | win32con.WS_EX_NOACTIVATE
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, ex_style)
        win32gui.SetLayeredWindowAttributes(hwnd, 0x000000, 0, win32con.LWA_COLORKEY)
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, 
                              win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
        return True
    except Exception as e:
        print(f"Transparent error: {e}")
        return False

class SDK:
    def __init__(self):
        self.pm = None
        self.base = 0
        
    def connect(self):
        try:
            self.pm = pymem.Pymem("BloodStrike.exe")
            self.base = self.get_module_base("BloodStrike.exe")
            print(f"[+] Connected! Base: 0x{self.base:X}")
            return True
        except:
            return False
    
    def get_module_base(self, name):
        for m in self.pm.list_modules():
            if m.name.lower() == name.lower():
                return m.lpBaseOfDll
        return 0
    
    def rpm_uint64(self, addr):
        try: return self.pm.read_longlong(addr)
        except: return 0
    
    def rpm_float(self, addr):
        try: return self.pm.read_float(addr)
        except: return 0.0
    
    def rpm_uint16(self, addr):
        try: return self.pm.read_ushort(addr)
        except: return 0
    
    def rpm_bytes(self, addr, size):
        try: return self.pm.read_bytes(addr, size)
        except: return b'\x00' * size

class Offsets:
    ClientEngine = 0x65F7AD0
    EntityList = 0x6E4D0D8
    CAM_POS_X, CAM_POS_Y, CAM_POS_Z = 124, 128, 132
    SCREEN_W, SCREEN_H = 752, 754
    FOV = 824
    ACTOR_INSTANCE = 0x18
    ACTOR_PROPS = 0x278
    ACTOR_COMPONENT = 0x18
    IENTITY = 0x40
    ENTITY_MASK = 0x2E0
    POSE = 0x18
    BIPED_POSE = 0x90
    TRANSFORM = 0x58
    BONE_MATRIX_OFFSET = 0x30
    IGameplay_offset = 0x58
    ClientPlayer_offset = 0x58
    CAMERA_OFFSET = 0x238
    LOCAL_ACTOR_OFFSET = 0x288

class Bones:
    HEAD = 8
    NECK = 7
    SPINE1 = 6
    SPINE2 = 5
    SPINE3 = 4
    PELVIS = 3
    SHOULDER_L = 14
    SHOULDER_R = 9
    ELBOW_L = 15
    ELBOW_R = 10
    WRIST_L = 16
    WRIST_R = 11
    BUTT_L = 22
    BUTT_R = 18
    KNEE_L = 23
    KNEE_R = 19
    FOOT_L = 24
    FOOT_R = 20
    
    ALL_BONES = [HEAD, NECK, SPINE1, SPINE2, SPINE3, PELVIS,
                 SHOULDER_L, SHOULDER_R, ELBOW_L, ELBOW_R, WRIST_L, WRIST_R,
                 BUTT_L, BUTT_R, KNEE_L, KNEE_R, FOOT_L, FOOT_R]
    
    CONNECTIONS = [
        (HEAD, NECK), (NECK, SPINE1), (SPINE1, SPINE2), (SPINE2, SPINE3), (SPINE3, PELVIS),
        (SPINE1, SHOULDER_L), (SHOULDER_L, ELBOW_L), (ELBOW_L, WRIST_L),
        (SPINE1, SHOULDER_R), (SHOULDER_R, ELBOW_R), (ELBOW_R, WRIST_R),
        (PELVIS, BUTT_L), (BUTT_L, KNEE_L), (KNEE_L, FOOT_L),
        (PELVIS, BUTT_R), (BUTT_R, KNEE_R), (KNEE_R, FOOT_R),
    ]

class XMFLOAT3X4:
    def __init__(self, data=None):
        if data and len(data) >= 12:
            self._11, self._12, self._13, self._14 = data[0:4]
            self._21, self._22, self._23, self._24 = data[4:8]
            self._31, self._32, self._33, self._34 = data[8:12]
        else:
            self._11 = self._12 = self._13 = self._14 = 0.0
            self._21 = self._22 = self._23 = self._24 = 0.0
            self._31 = self._32 = self._33 = self._34 = 0.0
    
    @classmethod
    def from_bytes(cls, data):
        if len(data) < 48: return cls()
        return cls(struct.unpack('12f', data))

class MathUtils:
    @staticmethod
    def matrix_add(bone_mat, pos_mat):
        out_x = (pos_mat._11 * bone_mat._32) + (pos_mat._14 * bone_mat._33) + (pos_mat._23 * bone_mat._34) + pos_mat._32
        out_y = (pos_mat._12 * bone_mat._32) + (pos_mat._21 * bone_mat._33) + (pos_mat._24 * bone_mat._34) + pos_mat._33
        out_z = (pos_mat._13 * bone_mat._32) + (pos_mat._22 * bone_mat._33) + (pos_mat._31 * bone_mat._34) + pos_mat._34
        return (out_x, out_y, out_z)

class W2S:
    @staticmethod
    def world_to_screen(sdk, camera_ptr, world_pos):
        if camera_ptr == 0: return None
        try:
            cam_x = sdk.rpm_float(camera_ptr + Offsets.CAM_POS_X)
            cam_y = sdk.rpm_float(camera_ptr + Offsets.CAM_POS_Y)
            cam_z = sdk.rpm_float(camera_ptr + Offsets.CAM_POS_Z)
            
            rel_x = world_pos[0] - cam_x
            rel_y = world_pos[1] - cam_y
            rel_z = world_pos[2] - cam_z
            
            v00 = sdk.rpm_float(camera_ptr + 772)
            v01 = sdk.rpm_float(camera_ptr + 784)
            v02 = sdk.rpm_float(camera_ptr + 796)
            v10 = sdk.rpm_float(camera_ptr + 776)
            v11 = sdk.rpm_float(camera_ptr + 788)
            v12 = sdk.rpm_float(camera_ptr + 800)
            v20 = sdk.rpm_float(camera_ptr + 780)
            v21 = sdk.rpm_float(camera_ptr + 792)
            v22 = sdk.rpm_float(camera_ptr + 804)
            
            px = rel_x * v00 + rel_y * v01 + rel_z * v02
            py = rel_x * v10 + rel_y * v11 + rel_z * v12
            pz_orig = rel_x * v20 + rel_y * v21 + rel_z * v22
            
            if pz_orig >= -0.01: return None
            
            pz = -pz_orig
            fov = sdk.rpm_float(camera_ptr + Offsets.FOV)
            f = 1.0 / math.tan((fov * 0.017453292) * 0.5)
            
            sw = float(sdk.rpm_uint16(camera_ptr + Offsets.SCREEN_W))
            sh = float(sdk.rpm_uint16(camera_ptr + Offsets.SCREEN_H))
            
            inv_z = 1.0 / max(abs(pz), 0.000001)
            x = ((px * inv_z) * f * sh + sw) * 0.5
            y = (sh - ((py * inv_z) * f * sh)) * 0.5
            
            return (int(x), int(y))
        except:
            return None

class ESPRenderer:
    def __init__(self):
        self.entities = []
        self.local_pos = None
        self.screen_size = (1920, 1080)
        
    def update_entities(self, sdk, camera_ptr, local_actor):
        self.entities = []
        try:
            entity_list = sdk.rpm_uint64(sdk.base + Offsets.EntityList)
            if not entity_list:
                return
            
            head = sdk.rpm_uint64(entity_list + 0x8)
            if not head:
                return
                
            current = sdk.rpm_uint64(head)
            count = 0
            
            while current and current != head and count < 256:
                entity = self.parse_entity(sdk, current, camera_ptr, local_actor)
                if entity:
                    self.entities.append(entity)
                current = sdk.rpm_uint64(current)
                count += 1
        except:
            pass
    
    def parse_entity(self, sdk, addr, camera_ptr, local_actor):
        try:
            actor_instance = sdk.rpm_uint64(addr + Offsets.ACTOR_INSTANCE)
            if not actor_instance: return None
            
            actor_props = sdk.rpm_uint64(actor_instance + Offsets.ACTOR_PROPS)
            if not actor_props: return None
            
            actor_component = sdk.rpm_uint64(actor_props + Offsets.ACTOR_COMPONENT)
            if not actor_component: return None
            
            ientity = sdk.rpm_uint64(actor_component + Offsets.IENTITY)
            if not ientity or ientity == local_actor: return None
            
            matrix_data = sdk.rpm_bytes(ientity + Offsets.TRANSFORM, 48)
            dx_trans = XMFLOAT3X4.from_bytes(matrix_data)
            position = (dx_trans._14, dx_trans._24, dx_trans._34)
            
            pose = sdk.rpm_uint64(actor_instance + Offsets.POSE)
            if not pose: return None
            
            biped_pose = sdk.rpm_uint64(pose + Offsets.BIPED_POSE)
            if not biped_pose: return None
            biped_pose += 0x8
            
            bone_screen = {}
            head_screen = None
            all_x, all_y = [], []
            
            for bone_id in Bones.ALL_BONES:
                bone_ptr = sdk.rpm_uint64(biped_pose + bone_id * 0x8)
                if not bone_ptr or bone_ptr < 0x10000: continue
                
                bone_data = sdk.rpm_bytes(bone_ptr + Offsets.BONE_MATRIX_OFFSET, 48)
                if len(bone_data) != 48: continue
                
                bone_mat = XMFLOAT3X4.from_bytes(bone_data)
                bone_world = MathUtils.matrix_add(bone_mat, dx_trans)
                bone_2d = W2S.world_to_screen(sdk, camera_ptr, bone_world)
                
                if bone_2d:
                    bx, by = bone_2d
                    if 0 < bx < self.screen_size[0] and 0 < by < self.screen_size[1]:
                        bone_screen[bone_id] = bone_2d
                        all_x.append(bx)
                        all_y.append(by)
                        if bone_id == Bones.HEAD:
                            head_screen = bone_2d
            
            if len(all_x) < 2: return None
            
            min_x, max_x = min(all_x), max(all_x)
            min_y, max_y = min(all_y), max(all_y)
            
            return {
                "bone_screen": bone_screen,
                "head_screen": head_screen,
                "box_min": (min_x, min_y),
                "box_max": (max_x, max_y)
            }
        except:
            return None

class SimpleMenu:
    def __init__(self):
        self.visible = True
        self.options = []
        self.selected_index = 0
        
    def add_option(self, text, callback, default_state=False, is_toggle=False, is_slider=False, min_val=0, max_val=100):
        self.options.append({
            "text": text,
            "callback": callback,
            "state": default_state,
            "is_toggle": is_toggle,
            "is_slider": is_slider,
            "min_val": min_val,
            "max_val": max_val,
            "value": default_state if is_slider else 0
        })
    
    def toggle_visibility(self):
        self.visible = not self.visible
        
    def move_up(self):
        if self.selected_index > 0:
            self.selected_index -= 1
            
    def move_down(self):
        if self.selected_index < len(self.options) - 1:
            self.selected_index += 1
            
    def select(self):
        if self.options:
            opt = self.options[self.selected_index]
            if opt["is_toggle"]:
                opt["state"] = not opt["state"]
            if opt["callback"]:
                if opt["is_slider"]:
                    opt["callback"](opt["value"])
                else:
                    opt["callback"](opt["state"])
                    
    def increase(self):
        if self.options:
            opt = self.options[self.selected_index]
            if opt["is_slider"]:
                opt["value"] = min(opt["max_val"], opt["value"] + 5)
                if opt["callback"]:
                    opt["callback"](opt["value"])
                    
    def decrease(self):
        if self.options:
            opt = self.options[self.selected_index]
            if opt["is_slider"]:
                opt["value"] = max(opt["min_val"], opt["value"] - 5)
                if opt["callback"]:
                    opt["callback"](opt["value"])

def is_playing(sdk):
    try:
        client_engine = sdk.rpm_uint64(sdk.base + Offsets.ClientEngine)
        if not client_engine:
            return False
        gameplay = sdk.rpm_uint64(client_engine + Offsets.IGameplay_offset)
        if not gameplay:
            return False
        client_player = sdk.rpm_uint64(gameplay + Offsets.ClientPlayer_offset)
        if not client_player:
            return False
        local_actor = sdk.rpm_uint64(client_player + Offsets.LOCAL_ACTOR_OFFSET)
        return local_actor != 0
    except:
        return False

def main():
    print("\n" + "="*50)
    print("[*] MAGIC CHEATS - BloodStrike")
    print("[*] Pygame Direct Overlay")
    print("="*50 + "\n")
    
    sdk = SDK()
    print("[*] Waiting for BloodStrike.exe...")
    while not sdk.connect():
        time.sleep(3)
    
    pygame.init()
    
    info = pygame.display.Info()
    screen_w = info.current_w
    screen_h = info.current_h
    
    screen = pygame.display.set_mode((screen_w, screen_h), pygame.NOFRAME)
    pygame.display.set_caption("MAGIC CHEATS")
    
    hwnd = pygame.display.get_wm_info()['window']
    make_window_transparent(hwnd)
    
    font = pygame.font.SysFont("Arial", 16, bold=True)
    small_font = pygame.font.SysFont("Arial", 14)
    
    menu = SimpleMenu()
    
    def toggle_esp(state):
        Globals.ESP_ENABLED = state
    def toggle_box(state):
        Globals.SHOW_BOX = state
    def toggle_bones(state):
        Globals.SHOW_BONES = state
    def toggle_line(state):
        Globals.SHOW_LINE = state
    def toggle_head(state):
        Globals.SHOW_HEAD = state
    def set_vertical_offset(value):
        Globals.VERTICAL_OFFSET = value
    def exit_program(state):
        Globals.OVERLAY_VISIBLE = False
    
    menu.add_option("ESP Enabled", toggle_esp, True, True)
    menu.add_option("Show Box", toggle_box, True, True)
    menu.add_option("Show Bones", toggle_bones, True, True)
    menu.add_option("Show Line", toggle_line, True, True)
    menu.add_option("Show Head Dot", toggle_head, True, True)
    menu.add_option("Vertical Offset", set_vertical_offset, 0, False, True, -100, 100)
    menu.add_option("Exit Program", exit_program, False, False)
    
    esp = ESPRenderer()
    esp.screen_size = (screen_w, screen_h)
    
    print(f"\n[+] Overlay created: {screen_w}x{screen_h}")
    print("[+] ESP Active!")
    print("[*] Controls:")
    print("    INSERT - Show/Hide Menu")
    print("    UP/DOWN - Navigate Menu")
    print("    LEFT/RIGHT - Adjust Slider")
    print("    ENTER - Select Option")
    print("    F6 - Exit\n")
    
    clock = pygame.time.Clock()
    
    insert_pressed = False
    up_pressed = False
    down_pressed = False
    left_pressed = False
    right_pressed = False
    enter_pressed = False
    
    while Globals.OVERLAY_VISIBLE:
        try:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    Globals.OVERLAY_VISIBLE = False
            
            if keyboard.is_pressed('F6'):
                break
                
            if keyboard.is_pressed('F8'):
                if not insert_pressed:
                    menu.toggle_visibility()
                    insert_pressed = True
            else:
                insert_pressed = False
                
            if menu.visible:
                if keyboard.is_pressed('up'):
                    if not up_pressed:
                        menu.move_up()
                        up_pressed = True
                else:
                    up_pressed = False
                    
                if keyboard.is_pressed('down'):
                    if not down_pressed:
                        menu.move_down()
                        down_pressed = True
                else:
                    down_pressed = False
                    
                if keyboard.is_pressed('left'):
                    if not left_pressed:
                        menu.decrease()
                        left_pressed = True
                else:
                    left_pressed = False
                    
                if keyboard.is_pressed('right'):
                    if not right_pressed:
                        menu.increase()
                        right_pressed = True
                else:
                    right_pressed = False
                    
                if keyboard.is_pressed('enter'):
                    if not enter_pressed:
                        menu.select()
                        enter_pressed = True
                else:
                    enter_pressed = False
            
            if is_playing(sdk):
                Globals.IS_PLAYING = True
                
                client_engine = sdk.rpm_uint64(sdk.base + Offsets.ClientEngine)
                if client_engine:
                    gameplay = sdk.rpm_uint64(client_engine + Offsets.IGameplay_offset)
                    if gameplay:
                        client_player = sdk.rpm_uint64(gameplay + Offsets.ClientPlayer_offset)
                        if client_player:
                            camera = sdk.rpm_uint64(client_player + Offsets.CAMERA_OFFSET)
                            local_actor = sdk.rpm_uint64(client_player + Offsets.LOCAL_ACTOR_OFFSET)
                            
                            if camera and local_actor:
                                matrix_data = sdk.rpm_bytes(local_actor + Offsets.TRANSFORM, 48)
                                local_mat = XMFLOAT3X4.from_bytes(matrix_data)
                                esp.local_pos = (local_mat._14, local_mat._24, local_mat._34)
                                esp.update_entities(sdk, camera, local_actor)
            else:
                Globals.IS_PLAYING = False
            
            screen.fill((0, 0, 0))
            
            if Globals.ESP_ENABLED and Globals.IS_PLAYING:
                sw, sh = esp.screen_size
                cx = sw // 2
                voff = Globals.VERTICAL_OFFSET
                
                for entity in esp.entities:
                    box_min = entity["box_min"]
                    box_max = entity["box_max"]
                    x1, y1 = box_min
                    x2, y2 = box_max
                    
                    y1 += voff
                    y2 += voff
                    
                    w, h = x2 - x1, y2 - y1
                    mid_x = (x1 + x2) * 0.5
                    
                    if Globals.SHOW_BOX:
                        pygame.draw.rect(screen, (255, 0, 0), (x1, y1, w, h), 2)
                    
                    if Globals.SHOW_BONES:
                        for a, b in Bones.CONNECTIONS:
                            p1 = entity["bone_screen"].get(a)
                            p2 = entity["bone_screen"].get(b)
                            if p1 and p2:
                                p1_offset = (p1[0], p1[1] + voff)
                                p2_offset = (p2[0], p2[1] + voff)
                                pygame.draw.line(screen, (0, 255, 0), p1_offset, p2_offset, 1)
                    
                    if Globals.SHOW_HEAD and entity["head_screen"]:
                        hx, hy = entity["head_screen"]
                        hy += voff
                        pygame.draw.circle(screen, (255, 255, 0), (int(hx), int(hy)), 5)
                    
                    if Globals.SHOW_LINE:
                        pygame.draw.line(screen, (255, 255, 0), (cx, sh), (mid_x, y2), 1)
            
            status = font.render(f"PLAYING: {Globals.IS_PLAYING} | ENTITIES: {len(esp.entities)}", True, (0, 255, 0))
            screen.blit(status, (10, screen_h - 30))
            
            hint = font.render("INSERT = Menu | F6 = Exit", True, (200, 200, 200))
            screen.blit(hint, (10, 10))
            
            if menu.visible:
                x, y = 50, 100
                width = 240
                item_height = 25
                menu_height = len(menu.options) * item_height + 40
                
                pygame.draw.rect(screen, (20, 20, 30), (x, y, width, menu_height))
                pygame.draw.rect(screen, (80, 80, 100), (x, y, width, menu_height), 2)
                
                pygame.draw.rect(screen, (40, 40, 60), (x, y, width, 25))
                title_text = font.render("MAGIC CHEATS", True, (255, 255, 0))
                screen.blit(title_text, (x + 10, y + 5))
                
                for i, opt in enumerate(menu.options):
                    y_pos = y + 30 + (i * item_height)
                    
                    if i == menu.selected_index:
                        pygame.draw.rect(screen, (60, 60, 80), (x + 2, y_pos - 2, width - 4, item_height))
                    
                    text = opt["text"]
                    if opt.get("is_toggle"):
                        prefix = "[X]" if opt.get("state", False) else "[ ]"
                        text = f"{prefix} {text}"
                        color = (0, 255, 0) if opt.get("state", False) else (200, 200, 200)
                    elif opt.get("is_slider"):
                        text = f"{text}: {opt.get('value', 0)}"
                        color = (255, 200, 0)
                    else:
                        color = (255, 255, 255)
                        
                    if i == menu.selected_index:
                        color = (255, 255, 0)
                    
                    text_surface = small_font.render(text, True, color)
                    screen.blit(text_surface, (x + 10, y_pos))
            
            pygame.display.flip()
            clock.tick(60)
            
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(0.01)
    
    pygame.quit()
    print("\n[*] ESP Stopped")

if __name__ == "__main__":
    main()