from abc import ABC, abstractmethod

class BaseSession(ABC):
    @abstractmethod
    def connect(self): pass

    @abstractmethod
    def disconnect(self): pass

    @abstractmethod
    def send(self, data: bytes): pass

    @abstractmethod
    def receive(self) -> bytes: pass
