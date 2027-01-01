# src/multiplayer/server.py

# General imports
import time
import socket
import threading
import numpy as np

# BlueSky imports
from bluesky import traf

# Plugin imports
from .protocol import FlightGearMultiplayerPacket, MAGIC, PROTOCOL_VERSION, POSITION_DATA_ID
from ..conversions.coordinates import geodetic2ecef, ecef2geodetic

class FlightGearMultiplayerServer:
    """
    FlightGear Multiplayer Server is responsible for receiving and sending FlightGear multiplayer UDP packets.
    
    The server has two functions listen and send running in two different threads. 
    Incoming FlightGear MultiPlayer packets are saved to the listen buffer. 
    This buffer contains the last received message per unique IP and port.

    The sending thread reads from send_buffer and sends the packet to specified address in the buffer. 
    """
    def __init__(self, receive_interface: str, receive_port: int):
        # Run signal
        self.run = False

        # Buffers
        self.listen_buffer = {}
        self.send_buffer = {}

        # Listen
        self.listen_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) 
        self.listen_socket.bind((receive_interface, receive_port))
        self.listen_thread = threading.Thread(target=self.listen)
        self.listen_thread.daemon = True
        self.listen_thread.start()

        # Send 
        self.send_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) 
        self.send_thread = threading.Thread(target=self.send)
        self.send_thread.daemon = True
        self.send_thread.start()

    def start(self) -> None:
        self.run = True

    def stop(self) -> None:
        self.run = False

    def listen(self) -> None:
        while True:
            if not self.run:
                time.sleep(1.0)
                continue
            else:
                try:
                    packet, address = self.listen_socket.recvfrom(4096) # buffer of 4096 bytes
                    header = (packet[:4]).decode('utf-8') 
                    if header == 'FGFS': # Check if header is a FlightGear MultiPlayer packet
                        # Save packet to the listen_buffer that is unique per address (ip, port)
                        self.listen_buffer[address] = FlightGearMultiplayerPacket.decode(packet) 
                        self.send_buffer[address] = packet

                    for address, packet in list(self.listen_buffer.items()):
                        packet: FlightGearMultiplayerPacket

                        alt, lat_deg, lon_deg, psi_deg, phi_deg, theta_deg = ecef2geodetic(packet.position, packet.orientation)
                        velocity = np.sqrt((packet.velocity[0]**2) + (packet.velocity[1]**2) + (packet.velocity[2]**2))

                        idx = traf.id2idx(packet.callsign)
                        if idx < 0:
                            traf.cre(packet.callsign, "B744", lat_deg, lon_deg, psi_deg, alt, velocity)
                        else:
                            traf.move(idx, lat_deg, lon_deg, alt, psi_deg, velocity, 0)
                            
                except Exception as e:
                    print(f"listen error {e}")
            
            time.sleep(0.1)

    def send(self) -> None:
        while True:
            if not self.run:
                time.sleep(1.0)
                continue
            else:
                for address, packet in list(self.listen_buffer.items()):
                    packet: FlightGearMultiplayerPacket
                    for callsign in traf.id:
                        if callsign != packet.callsign:
                            idx = traf.id2idx(callsign)
                            position, orientation = geodetic2ecef(traf.alt[idx], traf.lat[idx], traf.lon[idx], 0, 0, traf.hdg[idx])
                            packet_to_send = FlightGearMultiplayerPacket(
                                magic=MAGIC,
                                version=PROTOCOL_VERSION,
                                msg_id=POSITION_DATA_ID,
                                msg_len=0,
                                req_range_nm=0,
                                reply_port=0,
                                callsign=callsign,
                                model_name='Aircraft/747/Models/744.ac',
                                time=time.time(),
                                lag=0,
                                position=position,
                                orientation=orientation,
                                velocity=(traf.tas[idx], 0, 0),
                                angular_velocity=(0, 0, 0),
                                linear_acceleration=(0, 0, 0),
                                angular_acceleration=(0, 0, 0)).encode()
                            
                            self.send_socket.sendto(packet_to_send, address)
                    
            time.sleep(0.1)