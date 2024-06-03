   
import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.options import Options

from selenium.webdriver.firefox.service import Service as FirefoxService
from webdriver_manager.firefox import GeckoDriverManager
from datetime import date, timedelta, datetime
import re
import pytesseract
import cv2
import numpy as np


url_shom="https://maree.shom.fr/harbor"
harbor_name="ILES_DU_SALUT"
utc="-3"
seuil="2" # seuil à 2 m pour la marée
number_of_days=10
screenshot_path="chart2"
debug_ocr=False




def ocr(image_path,current_date):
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
    dilation = cv2.dilate(mask, rect_kernel, iterations = 5)
 
# Finding contours
    contours, hierarchy = cv2.findContours(dilation, cv2.RETR_EXTERNAL,
                                                 cv2.CHAIN_APPROX_NONE)
 # Creating a copy of image
    im2 = image.copy()
  
# Looping through the identified contours
# Then rectangular part is cropped and passed on
# to pytesseract for extracting text from it
# Extracted text is then written into the text file
    index=0
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
     
        cropped = im2[y:y + h, x:x + w]
        cropped = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
        cropped = cv2.bitwise_not(cropped)
        ret, cropped = cv2.threshold(cropped, 150, 255, cv2.THRESH_BINARY)
        if debug_ocr:
            cv2.imwrite(f'{image_path}-{index}.png', cropped)
            print(f'{image_path}-{index}.png')
        index=index+1
     
    # Apply OCR on the cropped image
        text = pytesseract.image_to_string(cropped,config='--psm 13 --oem 1 -c tessedit_char_whitelist="0123456789m:- ."')
        result = re.search(r".*([012]\d:[012345]\d).*", text)
        if result:
            liste_date_maree.append({"type": "seuil","date": datetime.strptime(f'{current_date} {result.group(1)}', "%Y-%m-%d %H:%M") })           
            
def screenshot(new_date):
    d1 = new_date.strftime("%Y-%m-%d")
    print(f"{d1}")

    
    driver.get(f'{url_shom}/{harbor_name}/hlt/0?date={d1}&utc={utc}')

    elements = driver.find_elements(By.CLASS_NAME, "radio-inline")
    for radio in elements:
        if(radio.text=="Seuil" or radio.text=="Threshold" ):
            radio.click()

    elements = driver.find_elements(By.ID, "chart-control-input")
    elements[0].send_keys("2")
    elements[0].send_keys(Keys.ENTER)

    elements = driver.find_elements(By.ID, "chart-canvas")
    for element in elements:
        element.screenshot(f"{screenshot_path}/chart-{d1}.png")
        ocr(f"{screenshot_path}/chart-{d1}.png",d1)

    elements = driver.find_elements(By.CLASS_NAME, "slick-current")
    for element in elements:
        rows=element.find_elements(By.TAG_NAME,"tr")
        for row in rows:
            result = re.search(r"(LW|HW) (\d\d:\d\d) (\d.\d\d) ---", row.text)
            if result:
                liste_date_maree.append({"type": result.group(1),"date": datetime.strptime(f'{d1} {result.group(2)}', "%Y-%m-%d %H:%M") })

today = date.today()
options = Options()
options.add_argument("--headless")

liste_date_maree=[]

driver = webdriver.Firefox(options=options,service=FirefoxService(GeckoDriverManager().install())) 
driver.implicitly_wait(3)
new_date=today
for i in range(0,number_of_days):
    screenshot(new_date) 
    new_date = new_date + timedelta(days=1)
driver.quit()

sorted_liste_date_maree = sorted(liste_date_maree, key=lambda x: x["date"])
seuil_courant=""


for i in range(len(sorted_liste_date_maree)):
    # Élément actuel
    current = sorted_liste_date_maree[i]
    
    # Élément précédent
    if i == 0:
        previous = sorted_liste_date_maree[0]  # Reste au début de la liste
    else:
        previous = sorted_liste_date_maree[i - 1]
    
    # Élément suivant
    if i == len(sorted_liste_date_maree) - 1:
        next = sorted_liste_date_maree[-1]  # Reste à la fin de la liste
    else:
        next = sorted_liste_date_maree[i + 1]
    
    if current["type"] == "HW" and ( next['date'].hour > 6 and previous['date'].hour < 19 ) :
        print(f"Debut: {previous['date']}, Marée Haute: {current['date']}, Fin: {next['date']}")
