import sys
import time
from ui import ButtonUI

print(chr(61)*40)
print(chr(80)+chr(82)+chr(85)+chr(69)+chr(66)+chr(65))
ui=ButtonUI(chr(80)+chr(108)+chr(97)+chr(121),lambda:None,lambda:None,lambda:None)
ui.start()
time.sleep(0.5)
ui.show(chr(84)+chr(101)+chr(115)+chr(116))
print(chr(79)+chr(75))
time.sleep(5)
ui.stop()