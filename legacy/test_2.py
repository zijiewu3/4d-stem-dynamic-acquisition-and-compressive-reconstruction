import requests
import copy
import json

dict_data = {'value':8040.0}
# Prepare the dictionary (a "value" with the value 8040.0)
data_json = json.dumps(dict_data)
files = requests.get('http://10.42.41.10/filewriter/api/1.8.0/status/files', data = data_json)
print(files.json())

r3 = requests.get('http://10.42.41.10/filewriter/api/1.8.0/config/mode', data=data_json)
print('fw mode', r3.json())

