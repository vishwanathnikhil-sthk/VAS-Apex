APEX 1.3.0 - how to set it up

Apex is a program for Windows 10 and 11. For a Mac, read README-MAC.txt. It opens in its own window. Nothing is on the web, and no browser is used.
One PC is the main PC and keeps the records. Every other PC runs the same program and joins it over the office network.
There is nothing else to install.

Already using 0.3.0? Read "To get a newer version later". Using 0.1.0 or 0.2.0? Read "From an older Apex" first.


THE MAIN PC (about 10 minutes)

 1. Choose a PC that stays on during working hours. Use the same Windows user on it every day.
 2. Right-click Apex.zip, choose Extract All, and extract it to C:\Apex 1.3.0. Do not run it from inside the zip.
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

Only the main PC needs it. Close the Apex window there, extract the new zip next to the old folder, and open Apex from the new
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

"Awaiting the main PC": check that the main PC is on, signed in to Windows, and on the same network. The page tries again by itself.
"No longer authorised": the PC was removed, or an earlier backup was restored. Join again with a new code.
A message with a code such as "A1B2C3": the error is saved under Settings, Data & Backup, Backups And Error Log. Send that text.
Apex does not open at all: send the file window.log from  %LOCALAPPDATA%\VijethaArc\Apex Window
