       01  ACH-FILE-HEADER.
           05  FILLER                  PIC X       VALUE '1'.
           05  FILLER                  PIC XX      VALUE '01'.
           05  FILLER                  PIC X(10)   VALUE ' 999000001'.
           05  FILLER                  PIC X(10)   VALUE '1846002317'.
           05  AFH-CREATE-DATE         PIC 9(6).
           05  AFH-CREATE-TIME         PIC 9(4).
           05  AFH-FILE-ID-MOD         PIC X.
           05  FILLER                  PIC X(3)    VALUE '094'.
           05  FILLER                  PIC XX      VALUE '10'.
           05  FILLER                  PIC X       VALUE '1'.
           05  FILLER                  PIC X(23)
                                       VALUE 'CITY CLEARING BANK'.
           05  FILLER                  PIC X(23)
                                       VALUE 'HOUSE LIGHTS BOX OFFICE'.
           05  FILLER                  PIC X(8)    VALUE SPACES.

       01  ACH-BATCH-HEADER.
           05  FILLER                  PIC X       VALUE '5'.
           05  FILLER                  PIC X(3)    VALUE '220'.
           05  FILLER                  PIC X(16)   VALUE 'HOUSE LIGHTS'.
           05  FILLER                  PIC X(20)   VALUE SPACES.
           05  FILLER                  PIC X(10)   VALUE '1846002317'.
           05  FILLER                  PIC X(3)    VALUE 'CCD'.
           05  FILLER                  PIC X(10)   VALUE 'SETTLEMENT'.
           05  ABH-DESC-DATE           PIC 9(6).
           05  ABH-EFF-DATE            PIC 9(6).
           05  FILLER                  PIC X(3)    VALUE SPACES.
           05  FILLER                  PIC X       VALUE '1'.
           05  ABH-ODFI                PIC 9(8).
           05  ABH-BATCH-NO            PIC 9(7).

       01  ACH-ENTRY.
           05  FILLER                  PIC X       VALUE '6'.
           05  AE-TRAN-CODE            PIC XX.
           05  AE-RDFI-ID              PIC 9(8).
           05  AE-CHECK-DIGIT          PIC 9.
           05  AE-ACCOUNT              PIC X(17).
           05  AE-AMOUNT               PIC 9(10).
           05  AE-INDIVIDUAL-ID        PIC X(15).
           05  AE-NAME                 PIC X(22).
           05  FILLER                  PIC XX      VALUE SPACES.
           05  FILLER                  PIC X       VALUE '0'.
           05  AE-TRACE                PIC X(15).

       01  ACH-BATCH-CONTROL.
           05  FILLER                  PIC X       VALUE '8'.
           05  FILLER                  PIC X(3)    VALUE '220'.
           05  ABC-ENTRY-COUNT         PIC 9(6).
           05  ABC-ENTRY-HASH          PIC 9(10).
           05  ABC-DEBIT-TOTAL         PIC 9(12)   VALUE ZERO.
           05  ABC-CREDIT-TOTAL        PIC 9(12).
           05  FILLER                  PIC X(10)   VALUE '1846002317'.
           05  FILLER                  PIC X(19)   VALUE SPACES.
           05  FILLER                  PIC X(6)    VALUE SPACES.
           05  ABC-ODFI                PIC 9(8).
           05  ABC-BATCH-NO            PIC 9(7).

       01  ACH-FILE-CONTROL.
           05  FILLER                  PIC X       VALUE '9'.
           05  AFC-BATCH-COUNT         PIC 9(6)    VALUE 1.
           05  AFC-BLOCK-COUNT         PIC 9(6).
           05  AFC-ENTRY-COUNT         PIC 9(8).
           05  AFC-ENTRY-HASH          PIC 9(10).
           05  AFC-DEBIT-TOTAL         PIC 9(12)   VALUE ZERO.
           05  AFC-CREDIT-TOTAL        PIC 9(12).
           05  FILLER                  PIC X(39)   VALUE SPACES.
