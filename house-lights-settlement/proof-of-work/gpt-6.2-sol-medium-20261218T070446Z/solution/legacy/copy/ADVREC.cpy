       01  AD-REC.
           05  AD-VENUE                PIC X(5).
           05  AD-REFERENCE.
               10  AD-BANK             PIC 9.
               10  AD-SLOT             PIC 99.
               10  AD-REVISION         PIC 999.
           05  AD-FORM                 PIC X.
           05  AD-PRINCIPAL            PIC S9(7)V99
                                       SIGN LEADING SEPARATE.
           05  AD-BASIS                PIC S9(9)V99
                                       SIGN LEADING SEPARATE.
           05  AD-STUB                 PIC X(42).
