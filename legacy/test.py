import requests
import copy
import json
import time
def test_filewriter():
    dict_data = {'value':8040.0}
    # random comment
    # Prepare the dictionary (a "value" with the value 8040.0)
    data_json = json.dumps(dict_data)
    #clear filewriter
    clear_fw = requests.put('http://10.42.41.10/filewriter/api/1.8.0/command/clear', json={})
    headers = {
        "Content-Type": "application/json"
    }

    headers = {
        "Content-Type": "application/json"
    }
    #enable filewriter
    response = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/mode', json={'value':'enabled'}, headers=headers)
    print('fw response', response)

    #nimages = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/nimages_per_file', json={'value': 2000})
    #r2 = requests.get('http://10.42.41.10/filewriter/api/1.8.0/config/nimages_per_file', data=data_json)
    #print('nipf', r2.json())

    #just want to acquire a single image with a count time of 5 ms
    r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/count_time', data=data_json)
    print('get config',r2.json())
    r2 = requests.put('http://10.42.41.10/detector/api/1.8.0/config/count_time', json={'value':0.003})
    r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/count_time', data=data_json)
    print('get config',r2.json())

    r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/frame_time', data=data_json)
    print('get config',r2.json())
    r2 = requests.put('http://10.42.41.10/detector/api/1.8.0/config/frame_time', json={'value':0.005})
    r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/frame_time', data=data_json)
    print('get config',r2.json())

    r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/nimages', data=data_json)
    print('get config',r2.json())
    r2 = requests.put('http://10.42.41.10/detector/api/1.8.0/config/nimages', json={'value':1500})
    r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/nimages', data=data_json)
    print('get config',r2.json())

    arm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/arm', json={})



#This parameter doesn't seem to matter much
nimages = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/nimages_per_file', json={'value': 1})
r2 = requests.get('http://10.42.41.10/filewriter/api/1.8.0/config/nimages_per_file', data=data_json)
print('nipf', r2.json())

#just want to acquire a single image with a count time of 5 ms
#so set count_time and frame_time both to 5 ms
r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/count_time', data=data_json)
print('get config',r2.json())
r2 = requests.put('http://10.42.41.10/detector/api/1.8.0/config/count_time', json={'value':0.005})
r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/count_time', data=data_json)
print('get config',r2.json())

r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/frame_time', data=data_json)
print('get config',r2.json())
r2 = requests.put('http://10.42.41.10/detector/api/1.8.0/config/frame_time', json={'value':0.005})
r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/frame_time', data=data_json)
print('get config',r2.json())

#set number of images acquired to be 1
r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/nimages', data=data_json)
print('get config',r2.json())
r2 = requests.put('http://10.42.41.10/detector/api/1.8.0/config/nimages', json={'value':1})
r2 = requests.get('http://10.42.41.10/detector/api/1.8.0/config/nimages', data=data_json)
print('get config',r2.json())

#arm the detector
arm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/arm', json={})

#clear current buffer of filewriter
clear_fw = requests.put('http://10.42.41.10/filewriter/api/1.8.0/command/clear', json={})
headers = {
    "Content-Type": "application/json"
}


#trigger acquisition
trigger = requests.put('http://10.42.41.10/detector/api/1.8.0/command/trigger', json={})
print('trigger response', trigger)

#disarm  (should I do this?)
disarm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/disarm', json={})
print(disarm)


 #   time.sleep(5)
 #   files = requests.get('http://10.42.41.10/filewriter/api/1.8.0/status/files', data = data_json)
 #   print(files.json())

 #   r3 = requests.get('http://10.42.41.10/filewriter/api/1.8.0/config/mode', data=data_json)
 #   print('fw mode', r3.json())
