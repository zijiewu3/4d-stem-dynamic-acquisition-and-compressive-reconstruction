import json
# Imports "JSON" library
import requests
import copy
# Imports "requests" library
dict_data = {'value':8040.0}
# Prepare the dictionary (a "value" with the value 8040.0)
data_json = json.dumps(dict_data)
# Convert the dictionary to JSON
r = requests.get('http://10.42.41.10/filewriter/api/1.8.0/status/state', data=data_json)
# Execute the request on the config value "photon_energy" (REPLACE <ADDRESS_of_DCU> and <
#VERSION> with the values of YOUR system)
print(r.status_code)
# Print the http status code (NOTE: Only http code 200 is OK, everything else is an error)
print(r.json())
# Print the returned JSON string. (Containing the names of the subsequently changed values)

r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/status/state', data
=data_json)

print(r2.status_code, r2.json())


r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/count_time', data
=data_json)
print('get config',r2.json())


response = requests.put('http://10.42.41.10/detector/api/1.8.0/config/count_time', json={'value':0.05})
print('response', response)
#r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/count_time', data
#=data_json)
#print('get new config',r2.json())

#r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/count_time', data
#=data_json)
#print('get new config now',r2.json())
import time

r3 = requests.get('http://10.42.41.10/filewriter/api/1.8.0/config/nimages_per_file', data=data_json)
print(r3.json())
requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/nimages_per_file', {'value':0})
print('config response', response)

r3 = requests.get('http://10.42.41.10/filewriter/api/1.8.0/config/name_pattern', data=data_json)
print(r3.json())
#requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/name_', 'value':500)

r3 = requests.get('http://10.42.41.10/filewriter/api/1.8.0/config/mode', data=data_json)
print('fw mode', r3.json())


r_config = 
headers = {
    "Content-Type": "application/json"
}
response = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/mode', json={'value':'enabled'}, headers=headers)
print('fw response', response)


r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/trigger_mode', data = data_json)
print('get config',r2.json())

arm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/arm', json={})
print(arm)

trigger = requests.put('http://10.42.41.10/detector/api/1.8.0/command/trigger', json={})
print(trigger)

r3 = requests.get('http://10.42.41.10/filewriter/api/1.8.0/config/mode', data=data_json)
print('fw mode', r3.json())

time.sleep(0.3)
disarm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/disarm', json = {})
print(disarm)

files = requests.get('http://10.42.41.10/filewriter/api/1.8.0/status/files', data = data_json)
print(files.json())

r3 = requests.get('http://10.42.41.10/filewriter/api/1.8.0/config/mode', data=data_json)
print('fw mode', r3.json())

eror = requests.get('http://10.42.41.10/filewriter/api/1.8.0/status/state', data=data_json)
print('state', eror.json())