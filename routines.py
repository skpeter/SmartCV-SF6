import configparser
import time
import sf6
import threading
import numpy as np
import core.core as core
from core.matching import findBestMatch
import re
client_name = "smartcv-sf6"
config = configparser.ConfigParser(interpolation=None)
config.read('config.ini', encoding='utf-8')
previous_states = [None] # list of previous states to be used for state change detection
char_ocr_attempts = 0
CHAR_OCR_MAX_TRIES = 5
_versus_is_online = False

payload = {
    "state": None,
    "round": 0,
    "players": [
        {
            "name": None,
            "character": None,
            "games": 0,
            "rounds": 0,
        },
        {
            "name": None,
            "character": None,
            "games": 0,
            "rounds": 0,
        }
    ]
}

def detect_character_select_screen(payload:dict, img, scale_x:float, scale_y:float):
    
    pixel = img.getpixel((int(15 * scale_x), int(860 * scale_y))) #boxes on the back
    pixel2 = img.getpixel((int(1840 * scale_x), int(485 * scale_y))) #blue paint
    
    target_color = (163, 51, 68)  #red
    target_color2 = (4, 65, 249)  #blue

    deviation = 0.15
    if config.getboolean('settings', 'debug_mode', fallback=False):
        core.print_with_time("Character select screen pixels - player 1:", pixel, "player 2:", pixel2, debug_only=True)
    
    if (core.is_within_deviation(pixel, target_color, deviation)
    and core.is_within_deviation(pixel2, target_color2, deviation)):
        payload['state'] = "character_select"
        if payload['round'] == 0:
            for player in payload['players']: player['name'] = None
        core.print_with_time("- Character select screen detected")
        if payload['state'] != previous_states[-1]:
            previous_states.append(payload['state'])
    return

def detect_characters(payload:dict, img, scale_x:float, scale_y:float, is_online_match=None):
    global char_ocr_attempts
    t1, t2, c1, c2 = None, None, None, None
    characters = []
    stitched = []
    img = np.array(img)
    if payload['state'] != "loading" or payload['players'][0]['character']: return
    if char_ocr_attempts >= CHAR_OCR_MAX_TRIES: return
    if is_online_match is None:
        is_online_match = _versus_is_online
    char_ocr_attempts += 1
    if not is_online_match:
        try:
            x,y,w,h = (int(225 * scale_x), int(915 * scale_y), int(1475 * scale_x), int(90 * scale_y))
            cropped = img[int(y):int(y+h), int(x):int(x+w)]
            stitched = core.stitch_text_regions(cropped, int(80 * scale_y), (255,255,255), margin=50, deviation=0.4) 
            cropped = stitched.copy()
            characters = core.read_text(cropped, contrast=2)
            if not characters:
                return
        except:
            pass
        if characters and len(characters) == 2:
            c1, _ = findBestMatch(characters[0], sf6.characters)
            c2, _ = findBestMatch(characters[1], sf6.characters)
    else: 
        x,y,w,h = (int(105 * scale_x), int(820 * scale_y), int(1814 * scale_x), int(127 * scale_y))
        cropped = img[int(y):int(y+h), int(x):int(x+w)]
        characters = core.read_text(cropped, contrast=2)
        if characters: characters = [ch for ch in characters if "win" not in ch.lower()]
        if characters and len(characters) >= 4:
            c1, _ = findBestMatch(characters[0], sf6.characters)
            c2, _ = findBestMatch(characters[1], sf6.characters)
            t1 = characters[2]
            t2 = characters[3]
        payload['players'][0]['name'], payload['players'][1]['name'] = t1, t2
    if not c1: return False
    payload['players'][0]['character'], payload['players'][1]['character'] = c1, c2
    core.print_with_time(f"{payload['players'][0]['name'] if payload['players'][0]['name'] else "Player 1"} as:", c1)
    core.print_with_time(f"{payload['players'][1]['name'] if payload['players'][1]['name'] else "Player 2"} as:", c2)
    return True

def detect_versus_screen(payload:dict, img, scale_x:float, scale_y:float):
    global char_ocr_attempts, _versus_is_online
    target_color = (86, 13, 143) #classic icon
    target_color2 = (159, 67, 15) # modern icon
    pixel = img.getpixel((int(62 * scale_x), int(859 * scale_y)))
    pixel2 = img.getpixel((int(1834 * scale_x), int(859 * scale_y)))
    deviation = 0.125
    if config.getboolean('settings', 'debug_mode', fallback=False):
        core.print_with_time("Versus screen pixels:", pixel, pixel2, debug_only=True)
    conditions = [
        core.is_within_deviation(pixel, target_color, deviation),
        core.is_within_deviation(pixel2, target_color, deviation),
        core.is_within_deviation(pixel, target_color2, deviation),
        core.is_within_deviation(pixel2, target_color2, deviation)
    ]
    if sum(conditions) == 2:
        payload['state'] = "loading"
        if payload['state'] != previous_states[-1]:
            previous_states.append(payload['state'])
            core.print_with_time("- Match is now loading...")
            payload['round'] = 0
            for player in payload['players']:
                player['rounds'] = 0
                player['character'] = None
            char_ocr_attempts = 0
            pixel = img.getpixel((int(62 * scale_x), int(840 * scale_y)))
            _versus_is_online = True if core.is_within_deviation(pixel, target_color, deviation) or core.is_within_deviation(pixel, target_color2, 0.1) else False
        detect_characters(payload, img, scale_x, scale_y, _versus_is_online)
    return

round_start_lock = False
def detect_round_start(payload:dict, img, scale_x:float, scale_y:float):
    global round_start_lock, ko_passes
    if round_start_lock: return
    target_color1 = (130, 1, 46)
    target_color2 = (18, 54, 140)
    pixel1 = img.getpixel((int(195 * scale_x), int(80 * scale_y)))  # left side
    pixel2 = img.getpixel((int(1725 * scale_x), int(80 * scale_y)))  # left side
    if core.is_within_deviation(pixel1, target_color1, 0.1) and core.is_within_deviation(pixel2, target_color2, 0.1):
        round_start_lock = True
        ko_passes = [0, 0]
        if len([player for player in payload['players'] if player['rounds'] == 2]) > 1: payload['round'] = 0
        payload['round'] += 1
        if payload['round'] == 1:
            for player in payload['players']: player['rounds'] = 0
        detect_scoreboard(payload, img, scale_x, scale_y)
        core.print_with_time(f"Round {payload['round']} starting")
        payload['state'] = "in_game"
        if payload['state'] != previous_states[-1]:
            previous_states.append(payload['state'])
        threading.Thread(target=round_start_unlock).start()

def round_start_unlock():
    global round_start_lock
    time.sleep(20)
    round_start_lock = False
    
def detect_scoreboard(payload:dict, img, scale_x:float, scale_y:float):
    offsets = [
        (int(635 * scale_x), int(15 * scale_y), int(40 * scale_x), int(30 * scale_y)),
        (int(1250 * scale_x), int(15 * scale_y), int(40 * scale_x), int(30 * scale_y))
    ]
    images = [
        "img/0.png",
        "img/1.png",
        "img/2.png",
    ]
    results1 = {im: core.detect_image(img, scale_x, scale_y, im, offsets[0]) for im in images}
    results2 = {im: core.detect_image(img, scale_x, scale_y, im, offsets[1]) for im in images}
    score1_img = max(results1, key=results1.get)
    score2_img = max(results2, key=results2.get)
    match1 = results1[score1_img]
    match2 = results2[score2_img]
        
    if config.getboolean('settings', 'debug_mode', fallback=False):
        core.print_with_time("Game template matching results:", (score1_img, match1), (score2_img, match2), end=' ')
        
    if match1 > 0.5 and match2 > 0.5:
        core.print_with_time("Detected score", with_time=False)
        payload['players'][0]['games'] = re.sub(r'[^012]', '', score1_img)
        payload['players'][1]['games'] = re.sub(r'[^012]', '', score2_img)
    else:
        if config.getboolean('settings', 'debug_mode', fallback=False) == True:
            core.print_with_time("No match", with_time=False)
    return

ko_passes = [0, 0]

ko_passes = [0, 0]
def detect_ko(payload:dict, img, scale_x:float, scale_y:float):
    global ko_passes
    if len([p for p in ko_passes if p > 1]) > 0: return
    # we need to detect if the drive is visible this means the HUD is being displayed and not being obstructed
    drive_pixel = img.getpixel((int(888 * scale_x), int(126 * scale_y)))
    drive_pixel2 = img.getpixel((int(1031 * scale_x), int(126 * scale_y)))
    drive_color = (95, 207, 40)
    drive_color2 = (218, 165, 44)
    drive_color3 = (158, 105, 56)
    drive_color4 = (240, 224, 219)
    conditions = [
        core.is_within_deviation(drive_pixel, drive_color, 0.09),
        core.is_within_deviation(drive_pixel, drive_color2, 0.09),
        core.is_within_deviation(drive_pixel, drive_color3, 0.1),
        core.is_within_deviation(drive_pixel, drive_color4, 0.15),
        core.is_within_deviation(drive_pixel2, drive_color, 0.09),
        core.is_within_deviation(drive_pixel2, drive_color2, 0.09),
        core.is_within_deviation(drive_pixel2, drive_color3, 0.1),
        core.is_within_deviation(drive_pixel2, drive_color4, 0.15)
    ]
    if not any(conditions):
        if config.getboolean('settings', 'debug_mode', fallback=False):
            core.print_with_time("KO detection skipped - HUD is obstructed", debug_only=True)
        return
    # pixel = img.getpixel((int(870 * scale_x), int(96 * scale_y)))
    pixel2 = img.getpixel((int(847 * scale_x), int(63 * scale_y)))
    # pixel3 = img.getpixel((int(1049 * scale_x), int(96 * scale_y)))
    pixel4 = img.getpixel((int(1074 * scale_x), int(63 * scale_y)))
    if config.getboolean('settings', 'debug_mode', fallback=False):
        core.print_with_time("KO detection pixels:", sum(pixel2), sum(pixel4), debug_only=True)
    dark_bar1 = True if sum(pixel2) < 450 else False
    dark_bar2 = True if sum(pixel4) < 450 else False
    if dark_bar1 ^ dark_bar2:
        if dark_bar1: ko_passes[1] += 1
        if dark_bar2: ko_passes[0] += 1
        if ko_passes[0] > 1 or ko_passes[1] > 1:
            core.print_with_time("K.O.", end=" ")
            winner = 0 if ko_passes[0] > 1 else 1
            payload['players'][winner]['rounds'] += 1
            core.print_with_time(f"by {payload['players'][winner]['character']}", with_time=False)
            if payload['players'][0]['rounds'] == 2 or payload['players'][1]['rounds'] == 2:
                core.print_with_time(f"{payload['players'][winner]['character']} wins!")
                payload['state'] = "game_end"
                payload['round'] = 0
                if payload['state'] != previous_states[-1]:
                    previous_states.append(payload['state'])
        return
    ko_passes = [max(p - 1, 0) for p in ko_passes]
    return


def detect_results(payload:dict, img, scale_x:float, scale_y:float):
    if len([player for player in payload['players'] if player['rounds'] == 2]): return
    if int(payload['players'][0]['games']) > 0 or int(payload['players'][1]['games']) > 0: return
    # this function only works when players don't mash the result screen so only really viable to validate end of a set 
    pixel = img.getpixel((int(963 * scale_x), int(855 * scale_y)))
    pixel2 = img.getpixel((int(784 * scale_x), int(927 * scale_y))) # win rate
    target_color = (173, 161, 157)
    target_color2 = (164, 16, 86)
    target_color3 = (48, 71, 187)
    if core.is_within_deviation(pixel, target_color, 0.25) and core.is_within_deviation(pixel2, target_color2, 0.25) and core.is_within_deviation(pixel2, target_color3, 0.25):
        result = core.read_text(img, (int(912 * scale_x), int(833 * scale_y), int(100 * scale_x), int(50 * scale_y)), low_text=0.2)
        if result and len(result) > 1: 
            if config.getboolean('settings', 'debug_mode', fallback=False): 
                core.print_with_time("Result text detected - validating results", result, end='')
            result = result[0].split('-')
            payload['players'][0]['games'] = result[0]
            payload['players'][1]['games'] = result[1]
            payload['round'] = 0

states_to_functions = {
    None: [detect_character_select_screen, detect_versus_screen],
    "character_select": [detect_versus_screen, detect_round_start],
    "loading": [detect_round_start, detect_characters],
    "in_game": [detect_character_select_screen, detect_round_start, detect_ko, detect_results],
    "game_end": [detect_results, detect_character_select_screen, detect_round_start, detect_versus_screen],
}