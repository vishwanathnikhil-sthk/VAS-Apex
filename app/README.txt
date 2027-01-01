APEX 1.4.10 - how to set it up

Apex is a program for Windows 10 and 11. For a Mac, read README-MAC.txt. It opens in its own window. Nothing is on the web, and no browser is used.
One PC is the main PC and keeps the records. Every other PC runs the same program and joins it over the office network.
There is nothing else to install.

Already using 0.3.0? Read "To get a newer version later". Using 0.1.0 or 0.2.0? Read "From an older Apex" first.


THE MAIN PC (about 10 minutes)

 1. Choose a PC that stays on during working hours. Use the same Windows user on it every day.
 2. Right-click Apex.zip, choose Extract All, and extract it to C:\Apex 1.4.10. Do not run it from inside the zip.
 3. Open the Apex folder in it and double-click Apex.
    If Windows says "Windows protected your PC", press More info, then Run anyway. Apex is not signed yet, so Windows asks once.
 4. Press Keep The Records Here.
 5. Type your name, a username and a password. You are now the Owner.

An Apex icon is now on the desktop. Closing the window does not stop the other PCs. Apex starts keeping
the records by itself when this Windows user signs in, and it stops this PC going to sleep by itself
while other PCs belong to it.


EVERY OTHER PC (about 3 minutes each)

 1. On the main PC: open Settings, People & Access, PCs. The first time, press Let Other PCs In, and Yes when Windows asks.
    The office network must be Private in Windows: Settings, Network and internet, Properties, Private network.
 2. Press Add A PC. A join code shows. It works for 30 minutes, on as many PCs as you like.
 3. Copy the same zip to the other PC with a USB drive or a shared folder. Extract it and double-click Apex.
 4. Press Join The Office, select the main PC, enter the code, and press Join.
 5. Sign in with your own username.

If the main PC is not in the list, open "My main PC is not in the list" and type its name. The name is at the top of its PCs page.
Both PCs must be on the same office network. A guest Wi-Fi often keeps PCs apart.
To stop a PC using Apex, press Remove beside it on the PCs page.


RECORDS IN ONEDRIVE, WITHOUT A MAIN PC

The records can be in a OneDrive folder that every PC has. Then no PC has to stay on. How it works:
 - One PC at a time has the records open, on its own disk. Others on the same office network work through it, all at once.
 - It sends the records to OneDrive about every 3 minutes (large records less often, up to 15), and when the Apex window closes. The next PC goes on from there.
 - A PC on another network cannot work at the same time. It waits until the first one has closed Apex.

Set it up in this order:

 1. On every PC: extract version 1.4.10, and check that OneDrive is running and signed in.
 2. On the main PC: press Back Up Now in Apex. Then close Apex on every other PC.
 3. On the main PC: double-click Apex Setup, press Records In OneDrive, check the folder, and press Move The Records To OneDrive.
    Press Yes when Windows asks about the network. The network must be Private in Windows, as above.
    With no Apex records yet, the button is called Start In OneDrive.
 4. In File Explorer, right-click the new folder Apex Records and choose Always keep on this device. Do this on every PC.
 5. If each person has an account of their own: share the folder in OneDrive with edit rights. They open it on the web and press
    Add shortcut to My files.
 6. On every other PC, when OneDrive shows the folder: Apex Setup, Records In OneDrive, choose the folder, Open The Records There.
    No join code is needed.

Every day:
 - Close the Apex window before you shut the PC down, and wait until OneDrive shows that it is up to date.
 - If a PC lost its power with the records open, open Apex on it again: it goes on by itself. If that PC cannot be used, press
   Open The Records Here on another one. The work since the last sending can be missing then.
 - Work that could not go into the records is never thrown away. Apex says so, and lists it in the folder Set Aside.

Keep in mind:
 - Everyone who can open the folder can read all records. When a person leaves, stop sharing the folder with them too. Removing
   their PC in Apex is not enough.
 - Once a PC has been removed, a PC that is new to the office waits until the Owner or an Admin presses Approve on the PCs page.
 - Do not edit, rename or move anything in the folder. The PDFs under business may be opened and copied.
 - Keep one backup outside OneDrive as well, such as on a USB drive: Settings, Data & Backup.
 - To go back to one main PC: close Apex on all others, then Apex Setup, Keep The Records Here. The others join with a join code.


THEN, IN THIS ORDER

 1. Settings, Company: check the address, PIN code and GSTIN. Add phone, email, bank details and the authorised signatory.
 2. Settings, Data & Backup, Projects And Accounts Settings: type a second backup folder, such as a OneDrive folder or a USB drive.
 3. Settings, Data & Backup, Backups And Error Log: press Back Up Now. The title should say "Backups are running".
 4. Settings, Rules & Limits: check the approval limits.
 5. Settings, People & Access, Users: add one user for each person. Never share a username.
 6. Catalogue, Products: add the items you quote most.
 7. Accounts, Books Of Accounts, Chart Of Accounts: rename "Bank: Main Current Account" to your bank.
 8. With your chartered accountant: Accounts, Books Of Accounts, Day Book, Opening Balances.


TO PRACTISE FIRST

Double-click Apex Practice. It opens a separate copy with invented customers. Nothing you do there touches the real one.
Usernames: owner, admin, sales, manager, site, accounts. Password for all: practice makes perfect


FROM AN OLDER APEX (0.1.0 or 0.2.0)

 1. On the PC where START-APEX was used, close the black Apex window.
 2. Follow THE MAIN PC above, on that same PC and with the same Windows user. Your records are already there, and a backup is
    made before anything changes.
 3. The old shortcuts on other PCs stop working. Delete them and follow EVERY OTHER PC.


TO GET A NEWER VERSION LATER

With records in OneDrive, every PC needs it: a PC with an older version cannot open records that a newer one has saved.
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
A message with a code such as "A1B2C3": the error is saved under Settings, Data & Backup, Backups And Error Log. Send that text.
Apex does not open at all: send the file window.log from  %LOCALAPPDATA%\VijethaArc\Apex Window
