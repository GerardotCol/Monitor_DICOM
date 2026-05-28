from pynetdicom import AE

def dicom_echo(ip, port, ae_title):
    # Crear una entidad de aplicación (AE) para el cliente
    ae = AE()
    
    # Agregar el contexto soportado para verificación (C-ECHO)
    ae.add_requested_context("1.2.840.10008.1.1")
    #ae.add_supported_context('Verification')
    
    # Intentar asociarse con el servidor DICOM
    assoc = ae.associate(ip, port, ae_title=ae_title)
    
    if assoc.is_established:
        # Enviar la solicitud C-ECHO
        status = assoc.send_c_echo()
        
        # Imprimir el estado de la respuesta
        #print(status.Status)
        print(ae_title, f"Echo status: {status.Status}")
        
        # Liberar la asociación
        assoc.release()
    else:
        print(ae_title, "Fallo en la asociación")

# Llamar a la función con los parámetros especificados

dicom_echo("10.2.1.35", 2104, "hgz11FIR")