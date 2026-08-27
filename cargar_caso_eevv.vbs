' ==============================================================================
' cargar_caso_eevv.vbs - Carga un preciario completo (IW31 + IW36) en SAP para
' la prestacion EEVV (Espacios Verdes ARBOLADO).
'
' DIFERENCIA CLAVE vs espacios verdes / cargar_caso.vbs:
'   En EEVV SAP exige que el PDF este adjunto ANTES de guardar la IW31. El
'   primer Save dispara el popup informativo:
'     "Para clase de orden: EVRE ... Es obligatorio adjuntar archivo"
'   Tras cerrarlo, SAP abre directamente el dialogo "Documento a cargar"
'   embebido en IW31 (no hace falta saltar a IW32 aparte). El flujo es:
'     Save  ->  popup info  ->  OK
'           ->  "Documento a cargar" (Titulo + OK)
'           ->  file picker (DY_PATH + DY_FILENAME + OK)
'           ->  "Esta seguro asignar archivo" -> Si
'           ->  "anexo correctamente" -> OK
'           ->  Save real            -> "Orden XXXX creada"
'   Por eso este VBS NO usa la transaccion IW32 separada.
'
' Entrada:  caso_eevv_input.txt  (mismo formato que caso_input.txt original)
' Salida:   caso_eevv_output.txt
' Log:      cargar_caso_eevv.log
'
' Sin MsgBox / InputBox. Todo el feedback va a caso_eevv_output.txt + log.
' ==============================================================================
Option Explicit

' --- Constantes de negocio (idem espacios verdes — Guido: "todo identico") ---
Const CLASE_IW31    = "EVRE"
Const CLASE_IW36    = "EVME"
Const UBIC_TEC      = "B-EV"
Const CLAVE_ACT     = "COM"
Const GPO_PLAN_31   = "EC0"
Const GPO_PLAN_36   = "ECH"
Const PUESTO_RESP   = "EVZ14C14"
Const EMPLAZAMIENTO = "0022"
Const AREA_EMPRESA  = "C14"

Const BASE_DIR      = "C:\Users\GCBA\Desktop\claude\arbolado"
Const INPUT_FILE    = "C:\Users\GCBA\Desktop\claude\arbolado\caso_eevv_input.txt"
Const OUTPUT_FILE   = "C:\Users\GCBA\Desktop\claude\arbolado\caso_eevv_output.txt"
Const LOG_FILE      = "C:\Users\GCBA\Desktop\claude\arbolado\cargar_caso_eevv.log"

Const PAUSA_S       = 300
Const PAUSA_M       = 800
Const PAUSA_L       = 1500
Const PAUSA_XL      = 2500

' --- Estado runtime ---
Dim sap, app, conn, session
Dim fsoG, logF
Dim caso         ' Scripting.Dictionary con datos del caso
Dim nro31, nro36
Dim fechaInicio, fechaFin, clasificacion

Set fsoG = CreateObject("Scripting.FileSystemObject")
Set logF = fsoG.OpenTextFile(LOG_FILE, 2, True)  ' 2 = ForWriting
Log "==== Inicio corrida EEVV: " & Now & " ===="

' --- 1) Leer input ---
On Error Resume Next
Set caso = LeerInput()
If Err.Number <> 0 Then
    EscribirError "leer_input", "No pude leer " & INPUT_FILE & ": " & Err.Description
    WScript.Quit 1
End If
On Error GoTo 0

Log "Caso: id=" & caso("n_presupuesto") & "  titulo=" & caso("titulo")
Log "PDF:  " & caso("pdf_path")

' --- 2) Calcular fechas del mes en curso ---
CalcularFechasMes
Log "Fechas: " & fechaInicio & " - " & fechaFin & "  clasif=" & clasificacion

' --- 3) Conectar a SAP ---
If Not ConectarSAP() Then
    EscribirError "conectar_sap", "No pude conectar a SAP. Asegurate de tener sesion abierta."
    WScript.Quit 1
End If
Log "Conectado a SAP"

' --- 4) IW31 (cabecera + Oper + Ampliac + Emplaz + Estados + ADJUNTAR PDF + Save) ---
'    Si el input trae `solo_iw36=1` + `nro_iw31_existente=<num>`, saltea IW31 y
'    arranca directo en IW36 sobre esa orden ya creada a mano. Util para
'    recuperar casos donde la IW31 quedo guardada pero no se llego a crear el
'    ARME (ej. el operador la cargo a mano).
If caso.Exists("solo_iw36") And caso("solo_iw36") = "1" Then
    nro31 = caso("nro_iw31_existente")
    Log "Modo solo_iw36 — uso IW31 existente: " & nro31
Else
    nro31 = CrearIW31()
    If nro31 = "" Then
        EscribirError "iw31", "No se creo la orden IW31. Ver " & LOG_FILE
        WScript.Quit 1
    End If
    Log "IW31 creada: " & nro31
End If

' --- 5) IW36 (orden administrativa) — IDENTICO a espacios verdes ---
nro36 = CrearIW36(nro31)
If nro36 = "" Then
    EscribirError "iw36", "No se creo la orden IW36. Ver " & LOG_FILE
    WScript.Quit 1
End If
Log "IW36 creada: " & nro36

' --- 6) OK ---
EscribirOK nro31, nro36
Log "==== Fin corrida OK ====  IW31=" & nro31 & "  IW36=" & nro36
logF.Close
WScript.Quit 0

' ==============================================================================
' FUNCIONES DE NEGOCIO
' ==============================================================================

Function CrearIW31()
    CrearIW31 = ""
    Ir "IW31"
    SetText "wnd[0]/usr/ctxtAUFPAR-PM_AUFART", CLASE_IW31
    SetText "wnd[0]/usr/subOBJECT:SAPLCOIH:7100/ctxtCAUFVD-TPLNR", UBIC_TEC
    Enter
    Pausa PAUSA_L

    ' Cabecera
    Maximize
    Dim baseCab : baseCab = FindBase("/subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-KTEXT")
    SetText baseCab & "/subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-KTEXT", Left(caso("titulo"), 40)

    Dim baseHdr : baseHdr = FindBase("/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154")
    SetText baseHdr & "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-INGPR", GPO_PLAN_31
    SetText baseHdr & "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-VAPLZ", PUESTO_RESP
    SetText baseHdr & "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-ILART", CLAVE_ACT

    Dim baseTerm : baseTerm = FindBase("/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subTERM:SAPLCOIH:7300")
    SetText baseTerm & "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GSTRP", fechaInicio
    SetText baseTerm & "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subTERM:SAPLCOIH:7300/ctxtCAUFVD-GLTRP", fechaFin

    Enter : Pausa PAUSA_S
    DescartarAdvertencias
    CerrarPopupSiAplica

    ' Pestania Oper
    If Not SeleccionarTabConRetry("tabpVGUE", "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010") Then
        Log "ERROR IW31: no pude activar pestania Oper"
        Exit Function
    End If

    Dim baseOp : baseOp = FindBase("/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010")
    Dim i, clave, cant
    For i = 0 To caso("n_claves") - 1
        clave = caso("clave_" & i)
        cant  = caso("cantidad_" & i)
        Dim dur : dur = caso("duracion_" & i)
        SetText baseOp & "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010/ctxtAFVGD-KTSCH[5," & i & "]", clave
        SetText baseOp & "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010/txtAFVGD-DAUNO[13," & i & "]", dur
        Log "  Clave " & i & ": " & clave & " dur=" & dur & " unidad=" & cant
        On Error Resume Next
        session.findById("wnd[0]").sendVKey 0
        On Error GoTo 0
        Pausa PAUSA_M
        DescartarAdvertencias
        CerrarPopupSiAplica
        baseOp = FindBase("/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010")
        SetAmpliacionParaFila i, baseOp, cant
        baseOp = FindBase("/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010")
    Next
    Pausa PAUSA_S

    ' Pestania Emplaz
    If Not SeleccionarTabConRetry("tabpILOA", "/tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150/subILOA:SAPMILA0:7000/ctxtILOA-STORT") Then
        Log "ERROR IW31: no pude activar pestania Emplaz"
        Exit Function
    End If

    Dim baseE : baseE = FindBase("/tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150/subILOA:SAPMILA0:7000")
    SetText baseE & "/tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150/subILOA:SAPMILA0:7000/ctxtILOA-STORT", EMPLAZAMIENTO
    SetText baseE & "/tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150/subILOA:SAPMILA0:7000/ctxtILOA-BEBER", AREA_EMPRESA
    SetText baseE & "/tabsTS_1100/tabpILOA/ssubSUB_AUFTRAG:SAPLCOIH:1150/subILOA:SAPMILA0:7000/txtILOA-EQFNR",  clasificacion

    ' Estados VERI + PROG
    SetEstadoOrden 1   ' VERI
    SetEstadoOrden 3   ' PROG

    ' === ESPECIFICO EEVV: adjuntar PDF antes del Save real ===
    ' Save #1: dispara el popup informativo "Es obligatorio adjuntar archivo"
    Log "  Save #1 (dispara popup obligatorio adjuntar)"
    Save
    Pausa PAUSA_L

    ' Cerrar popup informativo + adjuntar PDF embebido + volver
    If Not AdjuntarPDFEmbebidoEnIW31(caso("titulo"), caso("pdf_path")) Then
        Log "  ERROR: no pude completar el flujo de adjuntar PDF en IW31"
        Exit Function
    End If

    ' Save #2: ahora si SAP guarda la orden y la sbar trae "Orden X creada".
    ' Algunas variantes encadenan automaticamente el guardado tras adjuntar -
    ' por eso intentamos leer sbar ANTES y, si esta vacia, hacemos Save.
    Dim nro : nro = LeerNumeroSbar()
    If nro = "" Then
        Log "  Save #2 (post adjunto, sbar vacia)"
        Save
        Pausa PAUSA_XL
        DescartarAdvertencias
        ManejarPopupsHasta 3
        nro = LeerNumeroSbar()
    Else
        Log "  Orden ya guardada tras adjunto, nro detectado=" & nro
    End If
    CrearIW31 = nro
End Function

' --------------------------------------------------------------------------
' Cierra el popup informativo "obligatorio adjuntar archivo", completa el
' dialogo "Documento a cargar" y el file picker, y confirma los popups
' secuenciales. Devuelve True si llego al final sin error.
' --------------------------------------------------------------------------
Function AdjuntarPDFEmbebidoEnIW31(titulo, pdfPath)
    AdjuntarPDFEmbebidoEnIW31 = False
    Dim t, w1, txt, intentado_info, intentado_dialogo
    intentado_info = False
    intentado_dialogo = False

    ' --- (a) Esperar primer popup post-Save#1 ---
    ' Si lo que aparece ya es "Documento a cargar", saltea (lo agarra (b)).
    ' Si es el informativo ("Es obligatorio adjuntar archivo", titulo
    ' "Informacion"), lo cierra UNA vez y sale.
    For t = 1 To 30
        On Error Resume Next
        Set w1 = Nothing
        Set w1 = session.findById("wnd[1]")
        On Error GoTo 0
        If Not (w1 Is Nothing) Then
            txt = LCase(w1.Text)
            Log "  Popup tras Save #1 wnd[1]: '" & w1.Text & "'"
            ' Detectar Documento a cargar tambien chequeando si tiene el campo titulo
            Dim tieneCampoTitulo : tieneCampoTitulo = False
            On Error Resume Next
            Dim obj : Set obj = Nothing
            Set obj = session.findById("wnd[1]/usr/sub:SAPLSPO4:0300/txtSVALD-VALUE[0,21]")
            If Not (obj Is Nothing) Then tieneCampoTitulo = True
            On Error GoTo 0
            If InStr(txt, "documento") > 0 Or tieneCampoTitulo Then
                Log "  Sin popup intermedio: paso directo a Documento a cargar"
                Exit For
            End If
            ClickearOkPopup
            intentado_info = True
            Log "  Popup informativo cerrado"
            Pausa PAUSA_M
            Exit For
        End If
        WScript.Sleep 500
    Next
    If Not intentado_info Then
        Log "  (no apareció popup informativo previo, sigo)"
    End If

    ' --- (b) Esperar dialogo "Documento a cargar" (buscar en cualquier wnd[1..3]) ---
    Dim wndDoc : wndDoc = ""
    For t = 1 To 20
        wndDoc = WndConCampo("/usr/sub:SAPLSPO4:0300/txtSVALD-VALUE[0,21]")
        If wndDoc <> "" Then
            Log "  Dialogo 'Documento a cargar' detectado en " & t & "s (" & wndDoc & ")"
            intentado_dialogo = True
            Exit For
        End If
        WScript.Sleep 500
    Next
    If Not intentado_dialogo Then
        Log "  ERROR: no aparecio 'Documento a cargar' tras cerrar popup info"
        Exit Function
    End If

    ' --- (c) Cargar titulo en el dialogo ---
    On Error Resume Next
    session.findById(wndDoc & "/usr/sub:SAPLSPO4:0300/txtSVALD-VALUE[0,21]").text = Left(titulo, 40)
    If Err.Number <> 0 Then
        Err.Clear
        session.findById(wndDoc & "/usr/txtDRAW-DKTXT").text = Left(titulo, 40)
    End If
    On Error GoTo 0
    Pausa PAUSA_S
    ' OK del dialogo Documento a cargar
    On Error Resume Next
    session.findById(wndDoc & "/tbar[0]/btn[0]").press
    On Error GoTo 0
    Pausa PAUSA_L

    ' --- (d) File picker: separar pdfPath en dir + file y completar.
    '     El file picker capaz se abre como wnd[2] si Documento a cargar sigue
    '     siendo wnd[1] — buscamos cualquiera con DY_PATH.
    Dim dirPath, fileName, slashPos
    slashPos = InStrRev(pdfPath, "\")
    If slashPos > 0 Then
        dirPath = Left(pdfPath, slashPos)
        fileName = Mid(pdfPath, slashPos + 1)
    Else
        dirPath = "" : fileName = pdfPath
    End If
    Dim wndFP : wndFP = ""
    For t = 1 To 20
        wndFP = WndConCampo("/usr/ctxtDY_PATH")
        If wndFP <> "" Then Exit For
        WScript.Sleep 500
    Next
    If wndFP = "" Then
        Log "  ERROR: file picker (DY_PATH) no aparecio en wnd[1..3]"
        Exit Function
    End If
    Log "  File picker detectado en " & wndFP
    On Error Resume Next
    session.findById(wndFP & "/usr/ctxtDY_PATH").text = dirPath
    session.findById(wndFP & "/usr/ctxtDY_FILENAME").text = fileName
    session.findById(wndFP & "/tbar[0]/btn[0]").press
    On Error GoTo 0

    ' --- (e) Popups secuenciales del anexo ---
    EsperarPopupYClickSi 90, "Esta seguro asignar archivo / Permitir"
    EsperarPopupYClickSi 30, "anexo correctamente"

    AdjuntarPDFEmbebidoEnIW31 = True
End Function

' --------------------------------------------------------------------------
' Busca en wnd[1..3] el primero que tenga un campo dado (relativo al wnd).
' Devuelve "wnd[N]" o "" si ninguno lo tiene. Util cuando un popup puede
' estar en cualquier nivel modal (sucede cuando hay un dialog encima de otro).
' --------------------------------------------------------------------------
Function WndConCampo(suffixCampo)
    Dim idx, obj
    WndConCampo = ""
    For idx = 3 To 1 Step -1  ' del mas alto al mas bajo (el ultimo abierto)
        On Error Resume Next
        Set obj = Nothing
        Set obj = session.findById("wnd[" & idx & "]" & suffixCampo)
        On Error GoTo 0
        If Not (obj Is Nothing) Then
            WndConCampo = "wnd[" & idx & "]"
            Exit Function
        End If
    Next
End Function

' --------------------------------------------------------------------------
' Click "OK" generico para popups informativos: prueba primero
' wnd[1]/tbar[0]/btn[0] (tick verde de la toolbar superior), despues
' usr/btnSPOP-OPTION1, finalmente Enter sobre wnd[1].
' --------------------------------------------------------------------------
Sub ClickearOkPopup()
    On Error Resume Next
    Dim presionado : presionado = False
    session.findById("wnd[1]/tbar[0]/btn[0]").press
    If Err.Number = 0 Then presionado = True
    Err.Clear
    If Not presionado Then
        session.findById("wnd[1]/usr/btnSPOP-OPTION1").press
        If Err.Number = 0 Then presionado = True
        Err.Clear
    End If
    If Not presionado Then
        session.findById("wnd[1]").sendVKey 0
        Err.Clear
    End If
    On Error GoTo 0
End Sub

' --------------------------------------------------------------------------
' IW36 (orden administrativa) - IDENTICO al cargar_caso.vbs de espacios
' verdes. Copiado integro porque no hace falta cambiarlo.
' --------------------------------------------------------------------------
Function CrearIW36(numOrdenPrincipal)
    CrearIW36 = ""
    Ir "IW36"
    SetText "wnd[0]/usr/ctxtAUFPAR-PM_AUFART", CLASE_IW36
    SetText "wnd[0]/usr/ctxtCAUFVD-MAUFNR",    numOrdenPrincipal
    SetText "wnd[0]/usr/ctxtRC62C-REFNR",      numOrdenPrincipal
    Enter
    Pausa PAUSA_L
    ConfirmarPopupSi   ' "?Tomar datos del modelo?" -> Si

    Dim baseTit : baseTit = FindBase("/subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-KTEXT")
    SetText baseTit & "/subSUB_KOPF:SAPLCOIH:1102/txtCAUFVD-KTEXT", Left(caso("titulo"), 40)

    Dim baseHdr : baseHdr = FindBase("/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154")
    SetText baseHdr & "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-ILART", CLAVE_ACT
    SetText baseHdr & "/tabsTS_1100/tabpIHKZ/ssubSUB_AUFTRAG:SAPLCOIH:1120/subHEADER:SAPLCOIH:0154/ctxtCAUFVD-INGPR", GPO_PLAN_36
    Pausa PAUSA_S

    SetEstadoOrden 0   ' INIC
    SetEstadoOrden 2   ' EJEC

    Pausa PAUSA_L
    On Error Resume Next
    session.findById("wnd[0]/tbar[1]/btn[25]").press
    If Err.Number <> 0 Then
        Err.Clear
        session.findById("wnd[0]/tbar[1]/btn[20]").press
        If Err.Number <> 0 Then
            Err.Clear
            session.findById("wnd[0]/tbar[1]/btn[22]").press
        End If
    End If
    On Error GoTo 0
    Pausa PAUSA_L
    ManejarPopupsHasta 3

    session.findById("wnd[0]/tbar[0]/btn[11]").press
    Pausa PAUSA_XL
    ManejarPopupsHasta 3

    ' Leer el numero con reintentos y, si la sbar no lo da, BUSCAR la hija por
    ' IW38 en vez de declarar el fallo. Verificar releyendo: la sbar no es
    ' evidencia. Ver BuscarHijaDeOrden (caso 11191 de Rubro B, 27/08/2026).
    Dim n36, intento36
    n36 = ""
    For intento36 = 1 To 6
        n36 = LeerNumeroSbar()
        If n36 <> "" Then Exit For
        WScript.Sleep 800
        ManejarPopupsHasta 2
    Next
    If n36 = "" Then
        Log "  La sbar no dio el numero de la IW36. Busco la hija por IW38 (orden superior=" & numOrdenPrincipal & ")..."
        n36 = BuscarHijaDeOrden(numOrdenPrincipal)
        If n36 <> "" Then
            Log "  IW36 RECUPERADA por IW38: " & n36 & " (ya existia; la sbar no la mostro)"
        End If
    End If
    CrearIW36 = n36
End Function

' ==============================================================================
' HELPERS SAP — todos copiados de cargar_caso.vbs sin modificar
' ==============================================================================

Function ConectarSAP()
    On Error Resume Next
    Set sap = GetObject("SAPGUI")
    Set app = sap.GetScriptingEngine
    Set conn = app.Children(0)
    Set session = conn.Children(0)
    If session Is Nothing Or Err.Number <> 0 Then
        ConectarSAP = False
    Else
        ConectarSAP = True
    End If
    On Error GoTo 0
End Function

Sub Ir(tcode)
    ' Usar StartTransaction (API SAP) como primario: funciona desde CUALQUIER
    ' pantalla (incluso post-Save de IW31 que deja SAP en "Reporte de avisos
    ' EP1" sin campo okcd). Fallback al metodo viejo si StartTransaction falla.
    On Error Resume Next
    session.StartTransaction tcode
    If Err.Number = 0 Then
        Err.Clear
        On Error GoTo 0
        Pausa PAUSA_L
        ' Descartar popup "Datos no grabados" si aparece
        CerrarPopupSiAplica
        Exit Sub
    End If
    Err.Clear
    session.findById("wnd[0]/tbar[0]/okcd").text = "/N" & tcode
    Enter
    On Error GoTo 0
    Pausa PAUSA_L
End Sub

Sub Enter()
    On Error Resume Next
    session.findById("wnd[0]/tbar[0]/btn[0]").press
    On Error GoTo 0
End Sub

Sub Save()
    On Error Resume Next
    session.findById("wnd[0]/tbar[0]/btn[11]").press
    On Error GoTo 0
End Sub

Sub Volver()
    On Error Resume Next
    session.findById("wnd[0]/tbar[0]/btn[3]").press
    On Error GoTo 0
End Sub

Sub Maximize()
    On Error Resume Next
    session.findById("wnd[0]").maximize
    On Error GoTo 0
End Sub

Sub Pausa(ms)
    WScript.Sleep ms
End Sub

Sub SetText(path, valor)
    On Error Resume Next
    session.findById(path).text = valor
    If Err.Number <> 0 Then
        Log "  WARN SetText fallo en " & path & ": " & Err.Description
        Err.Clear
    End If
    On Error GoTo 0
End Sub

Function FindBase(suffix)
    Dim i, candidato, obj
    For i = 1100 To 1107
        candidato = "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:" & i
        On Error Resume Next
        Set obj = Nothing
        Set obj = session.findById(candidato & suffix)
        If Err.Number = 0 And Not (obj Is Nothing) Then
            FindBase = candidato
            Err.Clear
            On Error GoTo 0
            Exit Function
        End If
        Err.Clear
        On Error GoTo 0
    Next
    FindBase = "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1100"
End Function

Function SeleccionarTabConRetry(tabId, suffixDeContenido)
    Dim baseInicial, intentos, baseFinal
    baseInicial = FindBase("/tabsTS_1100/" & tabId)
    On Error Resume Next
    session.findById(baseInicial & "/tabsTS_1100/" & tabId).select
    On Error GoTo 0
    Pausa PAUSA_M
    CerrarPopupSiAplica

    For intentos = 1 To 15
        DescartarAdvertencias
        baseFinal = FindBase(suffixDeContenido)
        On Error Resume Next
        Dim obj : Set obj = Nothing
        Set obj = session.findById(baseFinal & suffixDeContenido)
        If Err.Number = 0 And Not (obj Is Nothing) Then
            Log "  Pestania " & tabId & " materializada (intento " & intentos & ", base=" & Right(baseFinal, 4) & ")"
            Err.Clear
            On Error GoTo 0
            SeleccionarTabConRetry = True
            Exit Function
        End If
        Err.Clear
        On Error GoTo 0
        Enter
        Pausa PAUSA_S
    Next
    Log "  ERROR: pestania " & tabId & " no materializo el subscreen " & suffixDeContenido
    SeleccionarTabConRetry = False
End Function

Sub DescartarAdvertencias()
    Dim intentos, sb
    For intentos = 1 To 4
        On Error Resume Next
        Set sb = Nothing
        Set sb = session.findById("wnd[0]/sbar")
        If sb Is Nothing Then Exit Sub
        If sb.MessageType = "W" Then
            Log "  Descartando warning sbar: " & sb.Text
            session.findById("wnd[0]/tbar[0]/btn[0]").press
            Pausa PAUSA_S
        Else
            Exit Sub
        End If
        On Error GoTo 0
    Next
End Sub

Sub EsperarPopupYClickSi(maxSegundos, descripcion)
    ' Itera wnd[1..3] cada segundo, toma el MAS ALTO (ultimo abierto = encima)
    ' y trata de cerrarlo. Si despues del intento el wnd sigue ahi, prueba la
    ' siguiente estrategia. 6 estrategias en orden — la ultima es SendKeys SO
    ' (Enter via teclado real), que actua como si el usuario apretara Enter.
    Dim t, idx, w, ultimoIdx
    For t = 1 To maxSegundos
        ultimoIdx = -1
        For idx = 3 To 1 Step -1
            On Error Resume Next
            Set w = Nothing
            Set w = session.findById("wnd[" & idx & "]")
            On Error GoTo 0
            If Not (w Is Nothing) Then
                ultimoIdx = idx
                Exit For
            End If
        Next
        If ultimoIdx >= 1 Then
            ' Loguear el TEXTO del popup, no solo el indice: cuando este popup
            ' se comio 90s el 07/08/2026, el log no alcanzaba para saber cual
            ' era ni por que no cerraba. El motor de Rubro B si lo loguea, y esa
            ' diferencia fue lo que permitio comparar y encontrar el bug.
            Dim txtPopup : txtPopup = ""
            On Error Resume Next
            txtPopup = session.findById("wnd[" & ultimoIdx & "]").Text
            On Error GoTo 0
            Log "  Popup en " & t & "s [" & descripcion & "] wnd[" & ultimoIdx & "]: " & txtPopup
            If CerrarWndConEstrategias(ultimoIdx) Then
                Log "  Popup cerrado OK"
                Pausa PAUSA_M
                Exit Sub
            End If
            Log "  WARN: ninguna estrategia cerro el popup, sigo intentando"
        End If
        WScript.Sleep 1000
    Next
    Log "  Timeout " & maxSegundos & "s esperando [" & descripcion & "]"
End Sub

' --------------------------------------------------------------------------
' Intenta cerrar wnd[idx] probando 6 estrategias en orden. Despues de cada
' una verifica que el wnd haya desaparecido. La ultima (SendKeys ENTER del
' SO) actua como si el usuario apretara Enter de teclado — bypassa la SAP
' Scripting API. Util para popups embebidos que no responden a .press.
' --------------------------------------------------------------------------
Function CerrarWndConEstrategias(idx)
    Dim wPath, estrategia, i, sh, w_check
    wPath = "wnd[" & idx & "]"

    ' Forzar SAP a foreground ANTES de cualquier intento. Sin foco real
    ' del SO el popup "Esta seguro" no responde a .press/.sendVKey — solo a
    ' SendKeys del SO (teclado real). Por eso SENDKEYS va primero en la
    ' lista de estrategias.
    On Error Resume Next
    Set sh = CreateObject("WScript.Shell")
    session.findById("wnd[0]").maximize
    WScript.Sleep 300
    Dim titulo0 : titulo0 = session.findById("wnd[0]").Text
    Dim activado : activado = False
    Dim intentoFoco
    For intentoFoco = 1 To 3
        activado = sh.AppActivate(titulo0)
        If activado Then Exit For
        WScript.Sleep 300
    Next
    WScript.Sleep 400
    On Error GoTo 0
    Dim estrategias
    ' Orden: primero los botones concretos (deterministas y no dependen del
    ' foco del SO), y SENDKEYS al final como ultimo recurso.
    '
    ' btnBUTTON_1 es EL boton del popup "¿Esta seguro asignar archivo?" — no es
    ' el btnSPOP-OPTION1 estandar. Ya estaba documentado en el motor de Rubro B
    ' (`espacios verdes\cargar_caso.vbs`, EsperarPopupYClickSi: "OJO: el boton es
    ' btnBUTTON_1, NO el btnSPOP-OPTION1 estandar", confirmado 08/06/2026) pero
    ' nunca se habia traido a este archivo. Sin el, ninguna de las estrategias
    ' apretaba nada real y el popup se comia los 90s del timeout: eso fue lo que
    ' hizo fallar la fila 4 el 07/08/2026. Rubro B, en la misma maquina y con el
    ' mismo popup, lo cierra en 1 segundo.
    '
    ' Esto tambien corrige el diagnostico viejo que decia que ".press/.sendVKey
    ' fallan en background y solo SendKeys atraviesa": no fallaban por el foco,
    ' fallaban porque apretaban un boton que en ese popup no existe.
    estrategias = Array( _
        "BTN:usr/btnSPOP-OPTION1", _
        "BTN:usr/btnBUTTON_1", _
        "BTN:tbar[0]/btn[0]", _
        "VKEY:0", _
        "BTN:usr/btnSPOP-VAROPT1", _
        "BTN:usr/btnSPOPLI-VAROPT1", _
        "SENDKEYS:{ENTER}" _
    )
    For i = 0 To UBound(estrategias)
        estrategia = estrategias(i)
        On Error Resume Next
        If Left(estrategia, 4) = "BTN:" Then
            session.findById(wPath & "/" & Mid(estrategia, 5)).press
        ElseIf Left(estrategia, 5) = "VKEY:" Then
            session.findById(wPath).sendVKey CInt(Mid(estrategia, 6))
        ElseIf Left(estrategia, 9) = "SENDKEYS:" Then
            ' Traer SAP a foreground y mandar tecla por SO
            session.findById("wnd[0]").maximize
            Set sh = CreateObject("WScript.Shell")
            sh.AppActivate session.findById("wnd[0]").Text
            WScript.Sleep 300
            sh.SendKeys Mid(estrategia, 10)
        End If
        On Error GoTo 0
        WScript.Sleep 700
        ' Verificar que el wnd haya desaparecido
        On Error Resume Next
        Set w_check = Nothing
        Set w_check = session.findById(wPath)
        On Error GoTo 0
        If w_check Is Nothing Then
            Log "    Cerrado con estrategia: " & estrategia
            CerrarWndConEstrategias = True
            Exit Function
        End If
    Next
    CerrarWndConEstrategias = False
End Function

Sub ManejarPopupsHasta(maxIntentos)
    Dim i, w1, btnSi
    For i = 1 To maxIntentos
        On Error Resume Next
        Set w1 = Nothing
        Set w1 = session.findById("wnd[1]")
        If Not (w1 Is Nothing) Then
            Set btnSi = Nothing
            Set btnSi = session.findById("wnd[1]/usr/btnSPOP-OPTION1")
            If Not (btnSi Is Nothing) Then
                btnSi.press
            Else
                session.findById("wnd[1]/tbar[0]/btn[0]").press
            End If
            Pausa PAUSA_M
        Else
            Exit For
        End If
        On Error GoTo 0
    Next
End Sub

Sub CerrarPopupSiAplica()
    On Error Resume Next
    Dim w1 : Set w1 = Nothing
    Set w1 = session.findById("wnd[1]")
    If Not (w1 Is Nothing) Then
        Dim btnSi : Set btnSi = Nothing
        Set btnSi = session.findById("wnd[1]/usr/btnSPOP-OPTION1")
        If Not (btnSi Is Nothing) Then
            btnSi.press
        Else
            session.findById("wnd[1]/tbar[0]/btn[0]").press
        End If
        Pausa PAUSA_S
    End If
    On Error GoTo 0
End Sub

Sub ConfirmarPopupSi()
    On Error Resume Next
    Dim w1 : Set w1 = Nothing
    Set w1 = session.findById("wnd[1]")
    If Not (w1 Is Nothing) Then
        Dim btnSi : Set btnSi = Nothing
        Set btnSi = session.findById("wnd[1]/usr/btnSPOP-OPTION1")
        If Not (btnSi Is Nothing) Then
            btnSi.press
        Else
            session.findById("wnd[1]/tbar[0]/btn[0]").press
        End If
        Pausa PAUSA_S
    End If
    On Error GoTo 0
End Sub

Sub PresionarBotonOkPopup()
    On Error Resume Next
    Dim w1 : Set w1 = Nothing
    Set w1 = session.findById("wnd[1]")
    If Not (w1 Is Nothing) Then
        session.findById("wnd[1]/tbar[0]/btn[0]").press
        Pausa PAUSA_S
    End If
    On Error GoTo 0
End Sub

Sub SetAmpliacionParaFila(filaIdx, baseOper, cantidad)
    Dim baseAmp, intentos
    baseAmp = "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:1200/subSUB_AVO_TABSTRIP:SAPLCOIH:1205/tabsTS_1205/tabpVGD5/ssubSUB_AVO_DETAIL:SAPLCOIH:1250"

    Dim tblPath
    tblPath = baseOper & "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/tblSAPLCOVGTCTRL_3010"
    On Error Resume Next
    session.findById(tblPath).selectedRows = CStr(filaIdx)
    session.findById(tblPath & "/ctxtAFVGD-KTSCH[5," & filaIdx & "]").setFocus
    On Error GoTo 0
    Pausa PAUSA_S

    Dim btnAmp : btnAmp = baseOper & "/tabsTS_1100/tabpVGUE/ssubSUB_AUFTRAG:SAPLCOVG:3010/btnBTN_VGD5"
    For intentos = 1 To 3
        On Error Resume Next
        session.findById(btnAmp).press
        On Error GoTo 0
        Pausa PAUSA_L
        CerrarPopupSiAplica
        On Error Resume Next
        Dim obj : Set obj = Nothing
        Set obj = session.findById(baseAmp & "/ctxtAFVGD-SLWID")
        On Error GoTo 0
        If Not (obj Is Nothing) Then
            Exit For
        End If
        Log "  Ampliac. fila " & filaIdx & " intento " & intentos & ": detalle no abrio, reintento"
        Pausa PAUSA_M
    Next

    On Error Resume Next
    Set obj = Nothing
    Set obj = session.findById(baseAmp & "/ctxtAFVGD-SLWID")
    If obj Is Nothing Then
        On Error GoTo 0
        Log "  ERROR Ampliac. fila " & filaIdx & ": no pude llegar a la pantalla detalle"
        Exit Sub
    End If
    On Error GoTo 0

    SetText baseAmp & "/ctxtAFVGD-SLWID", "UNIDAD"
    On Error Resume Next
    session.findById("wnd[0]").sendVKey 0
    On Error GoTo 0
    Pausa PAUSA_M
    SetText baseAmp & "/ctxtAFVGD-USR00", cantidad
    Pausa PAUSA_S
    Log "  Ampliac. fila " & filaIdx & ": UNIDAD=" & cantidad

    Volver
    Pausa PAUSA_M
    CerrarPopupSiAplica
End Sub

Sub SetEstadoOrden(filaRadio)
    SeleccionarTabIHKZ
    Pausa PAUSA_M

    Dim intento, bases, btnPath, i, obj, w1
    bases = Array(1100, 1101, 1102, 1107)
    For intento = 1 To 4
        For i = 0 To UBound(bases)
            btnPath = "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:" & bases(i) & "/subSUB_KOPF:SAPLCOIH:1102/btn%#AUTOTEXT001"
            On Error Resume Next
            Set obj = Nothing
            Set obj = session.findById(btnPath)
            If Err.Number = 0 And Not (obj Is Nothing) Then
                Err.Clear
                obj.press
                Pausa PAUSA_M
                Set w1 = Nothing
                Set w1 = session.findById("wnd[1]/usr/tblSAPLBSVATC_E")
                If Err.Number = 0 And Not (w1 Is Nothing) Then
                    session.findById("wnd[1]/usr/tblSAPLBSVATC_E/radJ_STMAINT-ANWS[0," & filaRadio & "]").selected = True
                    session.findById("wnd[1]/tbar[0]/btn[0]").press
                    Pausa PAUSA_M
                    Log "  SetEstadoOrden fila " & filaRadio & " via base " & bases(i) & " (intento " & intento & ")"
                    On Error GoTo 0
                    Exit Sub
                End If
                Err.Clear
            End If
            Err.Clear
            On Error GoTo 0
        Next
        Pausa PAUSA_M
    Next
    Log "  ERROR SetEstadoOrden: no encontre boton de estados ni popup despues de 4 intentos"
End Sub

Sub SeleccionarTabIHKZ()
    Dim b, candidato, obj
    For b = 1100 To 1107
        candidato = "wnd[0]/usr/subSUB_ALL:SAPLCOIH:3001/ssubSUB_LEVEL:SAPLCOIH:" & b & "/tabsTS_1100/tabpIHKZ"
        On Error Resume Next
        Set obj = Nothing
        Set obj = session.findById(candidato)
        If Err.Number = 0 And Not (obj Is Nothing) Then
            obj.select
            Err.Clear
            On Error GoTo 0
            Exit Sub
        End If
        Err.Clear
        On Error GoTo 0
    Next
End Sub

Function SbarTexto()
    ' Texto crudo de la barra de estado ("" si no se pudo leer).
    Dim t
    On Error Resume Next
    t = session.findById("wnd[0]/sbar").Text
    On Error GoTo 0
    SbarTexto = t
End Function

Function TxActual()
    On Error Resume Next
    TxActual = session.Info.Transaction
    If Err.Number <> 0 Then
        TxActual = "?"
        Err.Clear
    End If
    On Error GoTo 0
End Function

Function EnMenu()
    Dim tx : tx = TxActual()
    EnMenu = (tx = "S000" Or tx = "SESSION_MANAGER")
End Function

Sub DescartarPopupsSinGrabar(maxIntentos)
    ' OJO: aca NO se usa ManejarPopupsHasta, que aprieta "Si" (btnSPOP-OPTION1).
    ' Al salir de una orden a medio cargar el "Si" de datos no grabados GRABA, y
    ' crearia una orden basura. Se elige explicitamente "No" (OPTION2).
    Dim i, w1, btnNo
    For i = 1 To maxIntentos
        On Error Resume Next
        Set w1 = Nothing
        Set w1 = session.findById("wnd[1]")
        If w1 Is Nothing Then
            Err.Clear
            On Error GoTo 0
            Exit Sub
        End If
        Set btnNo = Nothing
        Set btnNo = session.findById("wnd[1]/usr/btnSPOP-OPTION2")
        If Not (btnNo Is Nothing) Then
            btnNo.press
        Else
            session.findById("wnd[1]/tbar[0]/btn[12]").press   ' Cancelar
        End If
        Err.Clear
        On Error GoTo 0
        Pausa PAUSA_M
    Next
End Sub

Sub ResetAMenuEEVV(etiqueta)
    ' Deja SAP en el menu principal y VERIFICA que quedo ahi (un /N que no
    ' proceso no avisa). Lo usa solo BuscarHijaDeOrden: el resto del flujo no
    ' cambia.
    '
    ' OJO - por que NO usa Ir(): el Ir() de ESTE motor llama a
    ' CerrarPopupSiAplica, que aprieta "Si" (btnSPOP-OPTION1), y sobre el popup
    ' "datos no grabados" de una orden a medio cargar el "Si" GRABA: crearia una
    ' orden basura. El Ir() del motor gemelo (..\espacios verdes\cargar_caso.vbs)
    ' es okcd simple y no toca popups, asi que alla el reset si puede usarlo.
    ' Son gemelos y ya divergieron: ver el CLAUDE.md de este proyecto.
    ' Aca se descarta SIEMPRE con "No" (OPTION2) y se navega con okcd directo.
    Dim intento
    For intento = 1 To 3
        If EnMenu() Then Exit Sub
        DescartarPopupsSinGrabar 3
        On Error Resume Next
        session.findById("wnd[0]/tbar[0]/okcd").text = "/N"
        session.findById("wnd[0]/tbar[0]/btn[0]").press
        On Error GoTo 0
        Pausa PAUSA_M
        DescartarPopupsSinGrabar 2
        Pausa PAUSA_M
    Next
    Log "  WARN reset " & etiqueta & ": SAP no volvio al menu principal (tx=" & TxActual() & ")"
End Sub

Function BuscarValorPorNombre(obj, nombreCampo)
    ' Recorre el arbol de controles y devuelve el .Text del primer campo cuyo
    ' .Name coincida. Buscar por NOMBRE y no por ID completo evita depender de
    ' la base del subscreen, que cambia.
    BuscarValorPorNombre = ""
    On Error Resume Next
    Dim c, t, r
    For Each c In obj.Children
        t = c.Type
        If t = "GuiTextField" Or t = "GuiCTextField" Then
            If c.Name = nombreCampo Then
                BuscarValorPorNombre = c.Text
                Exit Function
            End If
        End If
        r = BuscarValorPorNombre(c, nombreCampo)
        If r <> "" Then
            BuscarValorPorNombre = r
            Exit Function
        End If
    Next
    On Error GoTo 0
End Function

Function BuscarHijaDeOrden(padre)
    ' SOLO LECTURA. Via IW38 filtra por orden superior = padre y devuelve el
    ' numero de la IW36 hija, o "" si no hay ninguna. No graba nada.
    '
    ' Por que existe: el 27/08/2026, en Rubro B, la sesion degradada puso
    ' "Memoria escasa" en la sbar y tapo el "Orden ha sido actualizada con el
    ' numero NNNN". El motor declaro "no se creo la orden IW36" sobre una IW36
    ' que SI existia, y el caso quedo sin numero: la barrida del dia siguiente
    ' lo habria reprocesado y duplicado la orden. Este motor es gemelo del de
    ' Rubro B y tenia el mismo bug. La sbar no es evidencia; la orden se busca.
    BuscarHijaDeOrden = ""

    ResetAMenuEEVV "previo a buscar hija IW38"
    Ir "IW38"
    Pausa PAUSA_M

    On Error Resume Next
    session.findById("wnd[0]/usr/ctxtAUFNR-LOW").text = ""
    session.findById("wnd[0]/usr/ctxtMAUFNR-LOW").text = padre
    session.findById("wnd[0]/tbar[1]/btn[8]").press   ' F8 = ejecutar
    On Error GoTo 0
    Pausa PAUSA_XL

    Dim txt : txt = SbarTexto()
    If InStr(1, txt, "no se ha seleccionado", vbTextCompare) > 0 Then
        Log "  IW38: el padre " & padre & " no tiene hija (sbar: " & txt & ")"
        ResetAMenuEEVV "tras buscar hija IW38"
        Exit Function
    End If

    Dim cont : Set cont = Nothing
    On Error Resume Next
    Set cont = session.findById("wnd[0]/usr")
    On Error GoTo 0
    If cont Is Nothing Then
        Log "  IW38: no cai en la pantalla de la orden (sbar: " & txt & ")"
        ResetAMenuEEVV "tras buscar hija IW38"
        Exit Function
    End If

    Dim hija  : hija  = Trim(BuscarValorPorNombre(cont, "CAUFVD-AUFNR"))
    Dim madre : madre = Trim(BuscarValorPorNombre(cont, "CAUFVD-MAUFNR"))

    ' Solo se acepta si la pantalla confirma que cuelga del padre buscado y que
    ' no es el padre mismo: nro de hija igual al de la madre es el falso
    ' positivo clasico de cuando IW36 no llego a abrir.
    If hija <> "" And hija <> Trim(padre) And madre = Trim(padre) Then
        BuscarHijaDeOrden = hija
    Else
        Log "  IW38: lectura no concluyente (hija='" & hija & "' madre='" & madre & "' padre='" & padre & "')"
    End If

    ResetAMenuEEVV "tras buscar hija IW38"
End Function

Function LeerNumeroSbar()
    ' Distinguir "la sbar no dijo nada" de "la sbar dijo otra cosa": son dos
    ' fallas distintas. El 27/08/2026 el log de Rubro B decia "sbar vacio"
    ' cuando en realidad tenia "Memoria escasa".
    Dim texto, partes, p
    texto = SbarTexto()
    If texto = "" Then
        Log "  sbar: (vacia)"
    Else
        Log "  sbar: " & texto
    End If
    partes = Split(texto, " ")
    For Each p In partes
        If IsNumeric(Trim(p)) And Len(Trim(p)) >= 7 Then
            LeerNumeroSbar = Trim(p)
            Exit Function
        End If
    Next
    LeerNumeroSbar = ""
End Function

' ==============================================================================
' INPUT / OUTPUT / LOG
' ==============================================================================

Function LeerInput()
    Dim dict, f, linea, partes, k, v, claves
    Set dict = CreateObject("Scripting.Dictionary")
    Set f = fsoG.OpenTextFile(INPUT_FILE, 1)
    Do Until f.AtEndOfStream
        linea = Trim(f.ReadLine)
        If linea <> "" And Left(linea, 1) <> "#" Then
            partes = Split(linea, "=", 2)
            If UBound(partes) >= 1 Then
                k = Trim(partes(0))
                v = Trim(partes(1))
                dict(k) = v
            End If
        End If
    Loop
    f.Close

    claves = 0
    Do While dict.Exists("clave_" & claves)
        claves = claves + 1
    Loop
    dict("n_claves") = claves
    Set LeerInput = dict
End Function

Sub CalcularFechasMes()
    Dim hoy, y, m, primerDia, ultimoDia
    hoy = Date
    y = Year(hoy)
    m = Month(hoy)
    primerDia = DateSerial(y, m, 1)
    ultimoDia = DateSerial(y, m + 1, 1) - 1
    fechaInicio = Pad2(Day(primerDia)) & "." & Pad2(Month(primerDia)) & "." & Year(primerDia)
    fechaFin    = Pad2(Day(ultimoDia)) & "." & Pad2(Month(ultimoDia)) & "." & Year(ultimoDia)
    clasificacion = Pad2(m) & "/" & y
End Sub

Function Pad2(n)
    If n < 10 Then Pad2 = "0" & n Else Pad2 = CStr(n)
End Function

Sub EscribirOK(n31, n36)
    Dim f : Set f = fsoG.CreateTextFile(OUTPUT_FILE, True)
    f.WriteLine "status=OK"
    f.WriteLine "nro_iw31=" & n31
    f.WriteLine "nro_iw36=" & n36
    f.WriteLine "error_step="
    f.WriteLine "error_msg="
    f.WriteLine "log_path=" & LOG_FILE
    f.Close
End Sub

Sub EscribirError(paso, msg)
    Dim f : Set f = fsoG.CreateTextFile(OUTPUT_FILE, True)
    f.WriteLine "status=ERROR"
    f.WriteLine "nro_iw31=" & nro31
    f.WriteLine "nro_iw36="
    f.WriteLine "error_step=" & paso
    f.WriteLine "error_msg=" & msg
    f.WriteLine "log_path=" & LOG_FILE
    f.Close
    Log "ERROR [" & paso & "]: " & msg
End Sub

Sub Log(msg)
    logF.WriteLine FormatDateTime(Now, 0) & "  " & msg
End Sub
