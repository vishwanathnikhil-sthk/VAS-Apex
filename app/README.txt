APEX 2.0.0 - how to set it up

Apex is a program for Windows 10 and 11. For a Mac, read README-MAC.txt. It opens in its own window. Nothing is on the web, and no browser is used.
One PC is the main PC and keeps the records. Every other PC runs the same program and joins it over the office network.
There is nothing else to install.

Already using 0.3.0? Read "To get a newer version later". Using 0.1.0 or 0.2.0? Read "From an older Apex" first.


THE MAIN PC (about 10 minutes)

 1. Choose a PC that stays on during working hours. Use the same Windows user on it every day.
 2. Right-click Apex.zip, choose Extract All, and extract it to C:\Apex 2.0.0. Do not run it from inside the zip.
 3. Open the Apex folder in it and double-click Apex.
    If Windows says "Windows protected your PC", press More info, then Run anyway. Apex is not signed yet, so Windows asks once.
 4. Press Keep The Records Here.
 5. Type your name, a username and a password. You are now the Owner.

An Apex icon is now on the desktop. Closing the window does not stop the other PCs. Apex starts keeping
the records by itself when this Windows user signs in, and it stops this PC going to sleep by itself
while other PCs belong to it.


EVERY OTHER PC (about 3 minutes each)

 1. On the main PC: open Settings, PCs. The first time, press Let Other PCs In, and Yes when Windows asks.
    The office network must be Private in Windows: Settings, Network and internet, Properties, Private network.
 2. Press Add A PC. A join code shows. It works for 30 minutes, on as many PCs as you like.
 3. Copy the same zip to the other PC with a USB drive or a shared folder. Extract it and double-click Apex.
 4. Press Join The Office, select the main PC, enter the code, and press Join.
 5. Sign in with your own username.

If the main PC is not in the list, open "My main PC is not in the list" and type its name. The name is at the top of its PCs page.
Both PCs must be on the same office network. A guest Wi-Fi often keeps PCs apart.
To stop a PC using Apex, press Remove beside it on the PCs page.


RECORDS IN ONEDRIVE, EVERYONE AT ONCE

Every PC has its own copy of the records. The changes travel through a OneDrive folder. All can work at the same time, from the
office, home or site. No PC has to stay on. The files in the folder are locked, and open only with the office key.

If you used Apex 1.4 before, do this once, in this order:

 1. Close Apex on every PC. Wait until OneDrive shows that it is up to date.
 2. On the PC that used Apex last: extract version 2.0.0, open it, check that your latest records are there, and press Back Up Now.
 3. In OneDrive, make a new empty folder, such as Apex Office. Do not use the folder of the older version.
 4. On that same PC: close Apex, double-click Apex Setup, press Records In OneDrive, select the new folder, and press
    Put The Records In OneDrive.
 5. Open Apex, then Settings, PCs, and Show the office key. Write it down and keep it outside OneDrive. Nobody can open the files
    without it.
 6. Right-click the new folder in File Explorer and choose Always keep on this device.
 7. If each person has a OneDrive account of their own: share the folder with edit rights. They open it on the web and press
    Add shortcut to My files.

On every other PC, one PC after the other, when OneDrive has brought the folder:

 8. Extract version 2.0.0, double-click Apex Setup, press Records In OneDrive, select the folder, enter the office key, and press
    Open The Records There. The key is asked once on each PC.
 9. Keep the old folder for a month, then delete it.

New to Apex? Start at step 3. The button is then called Start In OneDrive.

Every day:
 - Before you shut a PC down, wait until OneDrive shows that it is up to date.
 - A change reaches the others when OneDrive has carried it, usually within a few minutes. Without internet you can go on working.
 - If two people change the same record at the same time, one change counts and the other is kept. Settings, PCs, Changed On Two PCs
   lists such cases, also a number that was given twice. Look there once a day.
 - To be sure of the bill numbers, let one PC issue the tax invoices.

Keep in mind:
 - When a person leaves, stop sharing the folder with them too. Removing their PC in Apex is not enough.
 - Do not edit, rename or move anything in the folder.
 - Keep one backup outside OneDrive as well, such as on a USB drive: Settings, Backups And Error Log.
 - To go back to one main PC: close Apex on all others, then Apex Setup, Keep The Records Here. The others join with a join code.


THEN, IN THIS ORDER

 1. Settings, Company: check the address, PIN code and GSTIN. Add phone, email, bank details and the authorised signatory.
 2. Settings, Limits And Holidays: type a second backup folder, such as a OneDrive folder or a USB drive.
 3. Settings, Backups And Error Log: press Back Up Now. The title should say "Backups are running".
 4. Settings, Rules And Limits: check the approval limits.
 5. Settings, Users: add one user for each person. Never share a username.
 6. Master Data, Products: add the items you quote most.
 7. Master Data, Chart Of Accounts: rename "Bank: Main Current Account" to your bank.
 8. With your chartered accountant: Accounts, Books Of Accounts, Day Book, Opening Balances.
 9. Settings, Process Owners And Clocks: check who answers for each process, and set the time limits.
10. Settings, Limits And Holidays: check the wastage limit.
11. Accounts, Books, Copy To Tally, Ledger Names: enter the company's name in Tally. Agree the ledger names with your CA, and let
    the CA import one file into a trial company first.


TO PRACTISE FIRST

Double-click Apex Practice. It opens a separate copy with invented customers. Nothing you do there touches the real one.
Usernames: owner, admin, sales, manager, site, accounts. Password for all: practice makes perfect


FROM AN OLDER APEX (0.1.0 or 0.2.0)

 1. On the PC where START-APEX was used, close the black Apex window.
 2. Follow THE MAIN PC above, on that same PC and with the same Windows user. Your records are already there, and a backup is
    made before anything changes.
 3. The old shortcuts on other PCs stop working. Delete them and follow EVERY OTHER PC.


TO GET A NEWER VERSION LATER

With records in OneDrive, every PC needs it: a PC with an older version cannot take the changes of a newer one.
With a main PC, only that one needs it. Close the Apex window there, extract the new zip next to the old folder, and open Apex from the new
folder. It takes over by itself, after a backup. The other PCs show the new version the next time they open a page.
Keep the old folder for a month.


TO RESTORE A BACKUP, OR MOVE TO A NEW MAIN PC

 1. On the PC that will keep the records, double-click Apex Setup. If an Apex window is open, close it first.
 2. Press Restore a backup, choose a copy or paste the path of one, and press Restore.
 3. The other PCs find the new main PC by themselves. PCs added after that backup was made need to join again.
 If you move to a new main PC, switch off Apex on the old one first: double-click Close Apex On This PC there, and do not open Apex there again.

Backups are in:  %LOCALAPPDATA%\VijethaArc\Apex\backups   (paste that in File Explorer's address bar)
Keep them private. Anyone with a backup can read the records.


TROUBLESHOOTING

"Awaiting the records": another PC has them open and cannot be reached, or OneDrive is still bringing them. The page tries again by
itself. Check that both PCs are on the same office network, or close Apex on the other one.

"Awaiting the main PC": check that the main PC is on, signed in to Windows, and on the same network. The page tries again by itself.
"This PC is not approved yet": the Owner or an Admin approves it under PCs. It then opens by itself.
"No longer authorised": the PC was removed, or an earlier backup was restored. Join again with a new code.
A message with a code such as "A1B2C3": the error is saved under Settings, Backups And Error Log. Send that text.
Apex does not open at all: send the file window.log from  %LOCALAPPDATA%\VijethaArc\Apex Window
