Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\info\OneDrive\Documents_Eta Consult\18. Scripts\202601_Offre_Acceptee_GUI"
WshShell.Run "python app.py", 0, False
