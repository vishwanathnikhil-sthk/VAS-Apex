APEX ON A MAC - how to set it up

Apex runs on macOS 13.3 or newer. There are two versions. Apple menu, About This Mac shows which one you need:
 Chip: Apple M1 or newer       Apex-...-Mac-Apple-Silicon.dmg
 Processor: Intel              Apex-...-Mac-Intel.dmg

A Mac can be the main PC or join one. Windows PCs and Macs work together. All should have the same version of Apex.


INSTALL (about 3 minutes)

 1. Open the .dmg file and drag Apex to Applications. Eject the disk image. Do not run Apex from inside it.
 2. Open Apex from Applications. Apex is not signed with Apple yet, so the Mac stops it the first time.
 3. Open System Settings, Privacy & Security. Scroll down to the line about Apex and press Open Anyway. The Mac asks this once for each version.
 4. If the Mac asks whether Apex may find devices on the local network, press Allow. Without it, this Mac cannot reach the other PCs.
    If it asks whether Apex may accept incoming connections, press Allow too.


THEN

To join the office: press Join The Office, select the main PC, enter the join code, and press Join.
To keep the records on this Mac: press Keep The Records Here. Everything after that is the same as on Windows.
To use records in OneDrive: press Records In OneDrive. On a Mac the folder is in Library/CloudStorage in your home folder, and Apex finds
it by itself. If the Mac asks whether Apex may use files of OneDrive, press Allow.
Read app/README.txt in the source for the order in which to set up the Company.

A Mac that keeps the records must stay on, with its user signed in. Apex stops it going to sleep by itself while other PCs
belong to it. A MacBook still sleeps when its lid is closed, so a desktop Mac is the better main PC.
Apex starts keeping the records by itself when that user signs in. The Mac says once that a background item was added.


THE TOOLS MENU, AT THE TOP OF THE SCREEN

 Apex Practice             A separate copy with invented customers. Password for all: practice makes perfect
 Apex Setup                Choose again how this Mac is used, or restore a backup
 Close Apex On This Mac    Stops keeping the records here, until Apex is opened again


A NEWER VERSION LATER

Close the Apex window, open the new .dmg, drag Apex to Applications and press Replace. Then open it.
If this Mac keeps the records, Apex takes over by itself, after a backup.


WHERE THINGS ARE

 Records    Library/Application Support/VijethaArc/Apex in your home folder. The backups are in the folder backups in it.
 Log        Library/Application Support/VijethaArc/Apex Window/window.log
 To open them, press Shift, Command and G in Finder, and type  ~/Library/Application Support/VijethaArc

To print a paper, press Save a copy, open it in Preview and print from there.


TO REMOVE APEX FROM A MAC

Select Tools, Close Apex On This Mac. Then move Apex from Applications to the Bin. The records stay in the folder above.
