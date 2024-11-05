from datetime import date, timedelta, datetime
from collections import OrderedDict
import json
import locale
import zoneinfo
import re
import pytesseract
import cv2
import numpy as np
import ephem
from jinja2 import Template
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.options import Options

from selenium.webdriver.firefox.service import Service as FirefoxService
from webdriver_manager.firefox import GeckoDriverManager

URL_SHOM = "https://maree.shom.fr/harbor"
HARBOR_NAME = "ILES_DU_SALUT"
UTC = "-3"
SEUIL_MIN = "2"  # seuil à 2 m pour la marée
HORIZON_JOUR = 10
SCREENSHOT_PATH = "screenshot"
OUTPUT_FILE="output/maree.html"
DEBUG_OCR = False
# Exemple d'utilisation pour Kourou :
LONGITUDE_KOUROU = '-52.78'
LATITUDE_KOUROU = '5.22'
FUSEAU_HORAIRE_KOUROU = 'America/Buenos_Aires'


def generate_html_with_jinja(data, template_file="table.html", output_file="maree.html"):
    """Génère un fichier HTML avec CSS à partir d'un OrderedDict en utilisant Jinja.

    Args:
        data: Un OrderedDict contenant les données de la table.
        template_file: Le nom du fichier template Jinja.
    """

    with open(template_file, 'r',encoding='UTF-8') as f:
        template = Template(f.read())

    with open(output_file, "w",encoding='UTF-8') as f:
        rendered_html = template.render(data=data)
        f.write(rendered_html)


def ocr(image_path, current_date):
    image = cv2.imread(image_path)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    lower = np.array([0, 0, 0])
    upper = np.array([179, 255, 59])
    mask = cv2.inRange(hsv, lower, upper)

# Specify structure shape and kernel size.
# Kernel size increases or decreases the area
# of the rectangle to be detected.
# A smaller value like (10, 10) will detect
# each word instead of a sentence.
    rect_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 1))

# Applying dilation on the threshold image
    dilation = cv2.dilate(mask, rect_kernel, iterations=10)

# Finding contours
    contours, hierarchy = cv2.findContours(dilation, cv2.RETR_EXTERNAL,
                                           cv2.CHAIN_APPROX_NONE)
 # Creating a copy of image
    im2 = image.copy()

# Looping through the identified contours
# Then rectangular part is cropped and passed on
# to pytesseract for extracting text from it
# Extracted text is then written into the text file
    index = 0
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)

        cropped = im2[y:y + h, x:x + w]
        cropped = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
        cropped = cv2.bitwise_not(cropped)
        ret, cropped = cv2.threshold(cropped, 150, 255, cv2.THRESH_BINARY)
        cropped = cv2.resize(cropped,None,fx=1.5,fy=1.5)
        if DEBUG_OCR:
            cv2.imwrite(f'{image_path}-{index}.png', cropped)
            print(f'{image_path}-{index}.png')
        index = index+1

    # Apply OCR on the cropped image
        text = pytesseract.image_to_string(
            cropped, config='--psm 11 --oem 1 -c tessedit_char_whitelist="IlO0123456789m:- ."')
        result = re.search(r".*([012]\d) ?[:\. ]? ?([012345]\d).*", text)
        print(text)
        if result:
            print (f'Texte détecté: {result.group(1)}:{result.group(2)}')
            current_aware_date = datetime.strptime(
                f'{current_date} {result.group(1)}:{result.group(2)}', "%Y-%m-%d %H:%M").replace(tzinfo=zoneinfo.ZoneInfo(FUSEAU_HORAIRE_KOUROU))
            liste_date_maree.append(
                {"type": "seuil", "date": current_aware_date})
        else:
            print("error during ocr")
            driver.quit()
            exit(1)


def heures_lever_coucher_locale(longitude, latitude, date, fuseau_horaire='UTC-3'):
    """Calcule les heures de lever et de coucher du soleil pour un lieu et une date donnés en heure locale.

    Args:
        longitude (str): Longitude du lieu.
        latitude (str): Latitude du lieu.
        date (datetime.date): Date pour laquelle effectuer le calcul.
        fuseau_horaire (str, optionnel): Fuseau horaire sous forme de chaîne (par exemple, 'UTC-3').

    Returns:
        tuple: Un tuple contenant l'heure de lever et l'heure de coucher du soleil en heure locale, ou None en cas d'erreur.
    """

    # Créer un observateur
    observateur = ephem.Observer()
    observateur.lon = longitude
    observateur.lat = latitude

    # Créer un objet représentant le Soleil
    soleil = ephem.Sun()

    try:
        observateur.date = date
        lever_utc = observateur.next_rising(soleil)
        coucher_utc = observateur.next_setting(soleil)

        # Convertir en heure locale
        fuseau = zoneinfo.ZoneInfo(fuseau_horaire)
        lever_local = lever_utc.datetime().replace(
            tzinfo=zoneinfo.ZoneInfo('UTC')).astimezone(fuseau)
        coucher_local = coucher_utc.datetime().replace(
            tzinfo=zoneinfo.ZoneInfo('UTC')).astimezone(fuseau)

        return lever_local, coucher_local
    except (ephem.NeverRisingError, ephem.NeverSettingError) as e:
        print(e)
        return None


def screenshot(new_date):
    new_date_string = new_date.strftime("%Y-%m-%d")

    driver.get(f'{URL_SHOM}/{HARBOR_NAME}/hlt/0?date={new_date_string}&utc={UTC}')

    elements = driver.find_elements(By.CLASS_NAME, "radio-inline")
    for radio in elements:
        if (radio.text == "Seuil" or radio.text == "Threshold"):
            radio.click()

    elements = driver.find_elements(By.ID, "chart-control-input")
    elements[0].send_keys("2")
    elements[0].send_keys(Keys.ENTER)

    elements = driver.find_elements(By.ID, "chart-canvas")
    for element in elements:
        element.screenshot(f"{SCREENSHOT_PATH}/chart-{new_date_string}.png")

    elements = driver.find_elements(By.CLASS_NAME, "slick-current")
    for element in elements:
        rows = element.find_elements(By.TAG_NAME, "tr")
        for row in rows:
            result = re.search(r"(LW|HW) (\d\d:\d\d) (\d.\d\d) ---", row.text)
            if result:
                current_aware_date = datetime.strptime(
                    f'{new_date_string} {result.group(2)}', "%Y-%m-%d %H:%M").replace(tzinfo=zoneinfo.ZoneInfo(FUSEAU_HORAIRE_KOUROU))
                liste_date_maree.append(
                    {"type": result.group(1), "date": current_aware_date})


def intersection(interval1, interval2):
    """Calcule l'intersection de deux intervalles de date.

    Args:
      interval1: Un tuple de deux objets datetime représentant le début et la fin du premier intervalle.
      interval2: Un tuple de deux objets datetime représentant le début et la fin du deuxième intervalle.

    Returns:
      Un tuple représentant l'intersection des deux intervalles, ou None s'il n'y en a pas.
    """

    debut_intersection = max(interval1[0], interval2[0])
    fin_intersection = min(interval1[1], interval2[1])

    if debut_intersection <= fin_intersection:
        return debut_intersection, fin_intersection
    else:
        return None


today = date.today()
options = Options()
options.add_argument("--headless")

liste_date_maree = []

driver = webdriver.Firefox(
options=options, service=FirefoxService(executable_path='/usr/local/bin/geckodriver'))
driver.implicitly_wait(3)
new_date = today
for i in range(0, HORIZON_JOUR):
    d1 = new_date.strftime("%Y-%m-%d")
    print(f"{d1}")
    screenshot(new_date)
    ocr(f"{SCREENSHOT_PATH}/chart-{d1}.png", d1)
    new_date = new_date + timedelta(days=1)
driver.quit()

sorted_liste_date_maree = sorted(liste_date_maree, key=lambda x: x["date"])

liste_finale = OrderedDict()
for i,current in enumerate(sorted_liste_date_maree):
    # Élément actuel
    #current = sorted_liste_date_maree[i]

    # Élément précédent
    if i == 0:
        previous_element = sorted_liste_date_maree[0]  # Reste au début de la liste
    else:
        previous_element = sorted_liste_date_maree[i - 1]

    # Élément suivant
    if i == len(sorted_liste_date_maree) - 1:
        next_element = sorted_liste_date_maree[-1]  # Reste à la fin de la liste
    else:
        next_element = sorted_liste_date_maree[i + 1]

    if current["type"] == "HW":
        lever, coucher = heures_lever_coucher_locale(
            LONGITUDE_KOUROU, LATITUDE_KOUROU, previous_element['date'].date(), FUSEAU_HORAIRE_KOUROU)
        result = intersection(
            (lever, coucher), (previous_element['date'], next_element['date']))
        if result is not None:
            debut = result[0]
            fin = result[1]
            haute = current['date']
            lc = locale.setlocale(locale.LC_TIME)
            try:
                locale.setlocale(locale.LC_TIME, "fr_FR.utf8")
                liste_finale.setdefault(debut.strftime("%A %d %B").title(), []).append({'debut': debut.strftime(
                    "%H:%M"), 'fin': fin.strftime("%H:%M"), 'haute': haute.strftime("%H:%M")})
            finally:
                locale.setlocale(locale.LC_TIME, lc)


# Générer le fichier HTML
generate_html_with_jinja(liste_finale,output_file=OUTPUT_FILE)
# convert to json
od1 = json.dumps(liste_finale, indent=4)
