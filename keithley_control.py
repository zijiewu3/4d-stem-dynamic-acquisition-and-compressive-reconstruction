import sys
from keithley2600 import Keithley2600
import subprocess
k = Keithley2600('TCPIP0::10.0.0.129::INSTR')

def sing_a_song(*args):
    print(k)
    k.beeper.beep(1, 261)
    k.beeper.beep(1, 392)
    k.beeper.beep(1, 440)
    k.beeper.beep(1, 392)

    return {"status": "200"}


def measure_voltage(*args):
    k.smua.source.func = k.smua.OUTPUT_DCAMPS 
    k.smua.source.rangei = 0.01                         # Modify to change upper curent limit
    k.smua.source.rangev = 10
    voltage = k.smua.measure.v()
    #self._ctrl.SetVal("Keithley_voltage",voltage)
    print("Voltage: "+str(voltage)+"V")
    return {"status": "200", "voltage": voltage}

def set_current(*args):
    current_int_value = int(args[0])
    current_float_value = float(args[1])
    k.smua.source.func = k.smua.OUTPUT_DCAMPS
    k.smua.source.rangei = 0.01
    k.smua.source.rangev = 10
    if current_float_value > k.smua.source.rangei:
        return {"status": "400", "message": f"Attempted current value of {current_float_value} exceeds limit of {k.smua.source.rangei}"}
    k.smua.source.leveli = current_float_value
    voltage = k.smua.measure.v()
    return {"status": "200", "set_current": current_float_value, "measured_voltage": voltage}

if __name__ == "__main__":
    
    FXNS = {
    "sing_a_song": sing_a_song,
    "measure_voltage": measure_voltage,
    "set_current": set_current
    }
    if len(sys.argv) < 2:
        print("No function name provided")
        sys.exit(1)
    fxn_name = sys.argv[1]
    print("Function to run: " + fxn_name)
    args = sys.argv[2:]
    print("With args: " + str(args))
    # script_str_arg = sys.argv[1]
    # script_int_arg = sys.argv[2]
    # script_float_arg = sys.argv[3]
    if fxn_name in FXNS:
        ret = FXNS[fxn_name](*args)
        print(ret)
        ret["function_ran"] = sys.argv[0]+'.'+fxn_name

        subprocess.run([f'{sys.executable}', 'TriggerClient.py', 'test_print_feedback.py', '--str', f'Returned: {ret}'], check=True)