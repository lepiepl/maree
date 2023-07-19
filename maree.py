   
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from selenium.webdriver.firefox.service import Service as FirefoxService
from webdriver_manager.firefox import GeckoDriverManager

driver = webdriver.Firefox(service=FirefoxService(GeckoDriverManager().install()))


# Setup chrome driver
#service = ChromeService(executable_path=ChromeDriverManager().install())
#driver = webdriver.Chrome(service=service)
# Navigate to the url
driver.implicitly_wait(40)
driver.get('https://maree.shom.fr/harbor/ILES_DU_SALUT/hlt/0?date=2023-07-19&utc=-3')


elements = driver.find_elements(By.CLASS_NAME, "radio-inline")
for radio in elements:
    print(radio.text)
    if(radio.text=="Seuil" or radio.text=="Threshold" ):
        radio.click()

elements = driver.find_elements(By.ID, "chart-control-input")
elements[0].send_keys("2")
elements[0].send_keys(Keys.ENTER)
driver.save_full_page_screenshot("test.png")


elements = driver.find_elements(By.ID, "chart-canvas")
for element in elements:
    element.screenshot("chart.png")




# Close the driver
driver.quit()