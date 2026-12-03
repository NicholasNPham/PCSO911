# Usernames and passwords are not kept here. They live in Windows Credential
# Manager, set once per machine with set_credentials.py.

# FTP
FTP_LINK = "ftp.your-server.com"
ABSOLUTE_PATH = "/absolute/path/on/ftp/server"

# STAC3
WEBSITE = "https://your-stac-instance.com"

# ALERT EMAILS (sent through Microsoft Graph)
EMAIL_TO = "recipient@yourdomain.com"
EMAIL_CC = "cc_recipient@yourdomain.com"
# The mailbox alerts are sent from. Must be inside the Exchange application
# access policy scope for the Graph app, or sendMail is refused.
SENDER_MAILBOX = "alerts-sender@yourdomain.com"

UNC_PATH_TO_H_DRIVE = r"\\server\share\path\to\h_drive"
CHROME_PATH = r"C:\path\to\chromedriver.exe"
# Seconds to wait after Remove from List and after Search before reading
# STAC's results. 0 turns it off. Required: PCSO911 will not start without it.
STAC_STEP_DELAY_SECONDS = 1
# True prints each STAC defendant name and directory name with their match
# tokens, on the screen only, never into the log. For diagnosing mismatches.
# Required: PCSO911 will not start without it.
SHOW_NAME_DEBUG = False

# REGEX
UNIVERSAL_CASE_NUMBER_PATTERN = r"your-ucn-regex-pattern"
