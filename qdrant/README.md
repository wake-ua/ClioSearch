## 🌟 Highlights  

Many of the open data portals we work with frequently suffer from service outages. This repository contains the steps and code required to deploy a **Qdrant** database in distributed mode, providing increased robustness against failures or node outages.

## 🔧 Setup  

Before deploying the database, a TLS certificate signing process is required to enable secure communication between nodes.  
The code required to perform this process is located in the following directories:

- `/Master/generacion_tls`
- `/Slave/generacion_tls`

The setup process is as follows:

1. **Master node**: Generate certificates using  
   `/Master/generacion_tls/01_generate_ca_and_master.sh`

2. **Slave nodes** (distributed deployment only): Generate certificates using  
   `/Slave/generacion_tls/02_generar_csr_esclavo.sh`  
   This script requires the IP address of the slave node as a parameter.  
   The master node IP must be adapted in the script code.

   - This script generates a `.csr` file that must be transferred to the master node for authorization.

3. **Master node** (distributed deployment only): Authorize the client using  
   `/Master/generacion_tls/03_firmar_cliente.sh`  
   This script requires the name of the CSR file to authorize and the IP address of the slave node.

   - This process generates two `.pem` files that must be transferred to the slave node to allow communication with the master.

4. **Optional (Search Service integration)**:  
   If the deployment is to be combined with the search service  
   (https://github.com/wake-ua/OpenDataSearch), the `cacert.pem` file must be copied into the TLS folder of the search service.

## 🧩 Execution Example  

Start the Qdrant services using the scripts `/Master/startQdrant.sh` and `/Slave/startQdrant.sh`  
(first the master node, then the slave nodes):

```
sh startQdrant.sh
```

💡 If any error occurs, or if a clean restart is required, stop and remove the Docker containers and delete the Qdrant storage directory on all machines.

To create collections, the file `ColeccionesQdrant.txt` is provided with examples of index creation.  
The contents of this file can be copied directly into the Qdrant interface and executed.

- For non-distributed deployments, comment out the lines:
  - `"shard_number": 3`
  - `"replication_factor": 2`

The Qdrant dashboard can be accessed at:

```
https://IP-MAQUINA:6333/dashboard
```
(When TLS is enabled, HTTPS is mandatory.)

Cluster status can be checked using:

```
curl -k https://IP-MAQUINA:6333/cluster -H "api-key: <QDRANT_API_KEY>"
```

Metrics:

```
curl -k "https://IP-MAQUINA:6333/metrics" -H "Authorization: Bearer <QDRANT_API_KEY>"
```

Memory usage and access metrics for each node:

```
curl -k https://IP-MAQUINA:6333/cluster -H "api-key: <QDRANT_API_KEY>"
```

## 🌟 Load Balancing  

To avoid routing all requests to a single machine, an **NGINX** service is configured as a load balancer.

1. Install NGINX:

```
sudo apt install nginx
```

2. Update the NGINX configuration:  
   Replace `/etc/nginx/nginx.conf` with the configuration file provided in the repository at `NGINX/nginx.conf`.

3. Configure node IPs:  
   Add the configuration file from the repository (`NGINX/qdrant.conf`) to the directory:

```
/etc/nginx/conf.d/
```

4. Copy TLS certificates:  
   Copy the TLS certificates generated during the TLS setup process (`cacert.pem`, `cert.pem`, and `key.pem`) to:

```
/etc/nginx/qdrant_tls
```

5. Restart the NGINX service:

```
sudo nginx -t && sudo systemctl reload nginx
```

6. After configuration, access Qdrant through port **8443** instead of **6333**:

```
curl -k https://10.58.167.110:8443/dashboard -H "api-key: <QDRANT_API_KEY>"
```

7. Load balancing logs can be checked to verify request distribution:

```
sudo cat /var/log/nginx/access.log
```
