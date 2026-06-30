import os
import customtkinter as ctk
from PIL import Image, ImageTk
import threading
import time

# Import your modules
import file_hunter
import net_hunter
import process_hunter
import regi_hunter
import schedule_hunter
import servis_hunter
import tempfile_hunter

# Set appearance mode and default color theme
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

class MalHunter(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        # Configure window
        self.title("MalHunter - Dynamic Malware Analysis")
        self.geometry("1200x800")
        self.minsize(1000, 700)
        
        # Bloodborne-inspired colors
        self.colors = {
            "bg_dark": "#171520",  # Dark bluish-black
            "accent_red": "#6e1c1c",  # Dark blood red
            "text_gold": "#b39c4d",  # Antique gold
            "highlight": "#492a3d",  # Deep purple
            "button_hover": "#382430",  # Dark burgundy
            "alert": "#8f1b27"  # Blood red
        }
        
        self.configure(fg_color=self.colors["bg_dark"])
        
        # Create main layout
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        # Create sidebar frame for buttons
        self.sidebar = ctk.CTkFrame(self, fg_color=self.colors["bg_dark"], width=200, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        
        # App title and header (clickable -> returns to the dashboard)
        self.logo_label = ctk.CTkLabel(self.sidebar, text="MalHunter", font=ctk.CTkFont(size=24, weight="bold"),
                                      text_color=self.colors["text_gold"], cursor="hand2")
        self.logo_label.pack(padx=20, pady=(20, 10))
        self.logo_label.bind("<Button-1>", lambda e: self.show_dashboard())

        self.tagline = ctk.CTkLabel(self.sidebar, text="Fear the Old Malware",
                                   font=ctk.CTkFont(size=12, slant="italic"),
                                   text_color=self.colors["accent_red"], cursor="hand2")
        self.tagline.pack(padx=20, pady=(0, 30))
        self.tagline.bind("<Button-1>", lambda e: self.show_dashboard())
        
        # Hunters Section Label
        self.hunters_label = ctk.CTkLabel(self.sidebar, text="HUNTERS", 
                                         font=ctk.CTkFont(size=14, weight="bold"),
                                         text_color=self.colors["text_gold"])
        self.hunters_label.pack(padx=20, pady=(0, 10), anchor="w")
        
        # Vertical separator
        self.separator = ctk.CTkFrame(self.sidebar, width=180, height=2, fg_color=self.colors["accent_red"])
        self.separator.pack(padx=20, pady=(0, 20))
        
        # Create button style
        self.button_font = ctk.CTkFont(size=14)
        
        # Define hunter modules with proper ordering
        self.hunter_modules = {
            "Process Hunter": process_hunter,
            "Service Hunter": servis_hunter,
            "Registry Hunter": regi_hunter,
            "Schedule Hunter": schedule_hunter,
            "File Hunter": file_hunter,
            "Temp File Hunter": tempfile_hunter,
            "Network Hunter": net_hunter
        }
        
        # Fixed order for buttons
        button_names = [
            "Process Hunter", 
            "Service Hunter", 
            "Registry Hunter", 
            "Schedule Hunter", 
            "File Hunter", 
            "Temp File Hunter",
            "Network Hunter"
        ]
        
        # Buttons container frame (using pack instead of grid for consistent spacing)
        self.button_frame = ctk.CTkFrame(self.sidebar, fg_color=self.colors["bg_dark"])
        self.button_frame.pack(fill="x", padx=0, pady=0)
        
        # Create buttons
        self.buttons = {}
        for name in button_names:
            module = self.hunter_modules[name]
            button = ctk.CTkButton(self.button_frame, text=name, 
                                  font=self.button_font,
                                  fg_color=self.colors["bg_dark"],
                                  text_color=self.colors["text_gold"],
                                  hover_color=self.colors["button_hover"],
                                  corner_radius=0,
                                  height=40,
                                  anchor="w",
                                  width=180,
                                  command=lambda m=module, n=name: self.show_module(m, n))
            button.pack(fill="x", padx=10, pady=(0, 5))
            self.buttons[name] = button
        
        # Add a spacer to push the status to the bottom
        self.spacer = ctk.CTkFrame(self.sidebar, fg_color=self.colors["bg_dark"], height=10)
        self.spacer.pack(fill="x", expand=True)
        
        # Add a monitoring status indicator at the bottom
        self.status_frame = ctk.CTkFrame(self.sidebar, fg_color=self.colors["bg_dark"], height=40)
        self.status_frame.pack(fill="x", padx=10, pady=10)
        
        # Arrange status elements horizontally
        self.status_indicator = ctk.CTkLabel(self.status_frame, text="⦿", 
                                           font=ctk.CTkFont(size=20),
                                           text_color=self.colors["accent_red"])
        self.status_indicator.pack(side="left", padx=(10, 5))
        
        self.status_text = ctk.CTkLabel(self.status_frame, text="Monitoring Inactive", 
                                      font=ctk.CTkFont(size=12),
                                      text_color=self.colors["text_gold"])
        self.status_text.pack(side="left", padx=5)
        
        # Control button (Start/Stop)
        self.control_button = ctk.CTkButton(self.sidebar, text="Start Monitoring", 
                                          font=self.button_font,
                                          fg_color=self.colors["accent_red"],
                                          hover_color="#8f2020",
                                          corner_radius=4,
                                          command=self.toggle_monitoring)
        self.control_button.pack(fill="x", padx=20, pady=(0, 20))
        
        # Main content frame with notebook design
        self.content_frame = ctk.CTkFrame(self, fg_color=self.colors["bg_dark"], corner_radius=0)
        self.content_frame.grid(row=0, column=1, sticky="nsew", padx=0, pady=0)
        self.content_frame.grid_columnconfigure(0, weight=1)
        self.content_frame.grid_rowconfigure(1, weight=1)
        
        # Header for content area
        self.content_header = ctk.CTkFrame(self.content_frame, fg_color=self.colors["highlight"], height=50, corner_radius=0)
        self.content_header.grid(row=0, column=0, sticky="ew", padx=0, pady=0)
        
        self.header_title = ctk.CTkLabel(self.content_header, text="Dashboard", 
                                        font=ctk.CTkFont(size=18, weight="bold"),
                                        text_color=self.colors["text_gold"])
        self.header_title.grid(row=0, column=0, padx=20, pady=10, sticky="w")
        
        # Notebook content area
        self.notebook_content = ctk.CTkFrame(self.content_frame, fg_color=self.colors["bg_dark"])
        self.notebook_content.grid(row=1, column=0, sticky="nsew", padx=20, pady=20)
        self.notebook_content.grid_columnconfigure(0, weight=1)
        self.notebook_content.grid_rowconfigure(0, weight=1)
        
        # Current active module and cleanup function
        self.active_module = None
        self.module_cleanup = None  # Store the active module's cleanup function
        self.monitoring = False
        self.monitor_thread = None
        
        # Bind window closing event
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # Show dashboard initially
        self.show_dashboard()
        
    def on_closing(self):
        """Handle cleanup when the application is closed"""
        print("Application closing, cleaning up resources...")
        
        # Clean up the active module
        if self.module_cleanup:
            try:
                self.module_cleanup()
                print("Cleaned up active module")
            except Exception as e:
                print(f"Error during final module cleanup: {str(e)}")
        
        # Stop monitoring if active
        if self.monitoring:
            print("Stopping monitoring...")
            self.monitoring = False
            # Wait briefly for monitor thread to finish
            if self.monitor_thread and self.monitor_thread.is_alive():
                self.monitor_thread.join(timeout=1.0)
        
        # Destroy the application
        print("Closing application")
        self.destroy()
        
    def show_dashboard(self):
        """Show the main dashboard when no specific module is selected"""
        # Clean up the previous module if exists
        if self.module_cleanup:
            try:
                self.module_cleanup()
                print("Cleaned up module when returning to dashboard")
            except Exception as e:
                print(f"Error during module cleanup: {str(e)}")
            self.module_cleanup = None

        # No hunter is displayed on the dashboard, so nothing to monitor.
        self.active_module = None

        # Clear the current content
        for widget in self.notebook_content.winfo_children():
            widget.destroy()

        self.header_title.configure(text="Dashboard")
        
        # Reset all button colors
        for name, button in self.buttons.items():
            button.configure(fg_color=self.colors["bg_dark"])
        
        # Create dashboard content
        dashboard = ctk.CTkFrame(self.notebook_content, fg_color=self.colors["bg_dark"])
        dashboard.grid(row=0, column=0, sticky="nsew")
        dashboard.grid_columnconfigure(0, weight=1)
        
        # Welcome message
        welcome = ctk.CTkLabel(dashboard, text="Welcome to MalHunter", 
                              font=ctk.CTkFont(size=24, weight="bold"),
                              text_color=self.colors["text_gold"])
        welcome.grid(row=0, column=0, padx=20, pady=(40, 10))
        
        tagline = ctk.CTkLabel(dashboard, text="Dynamic Malware Analysis Tool",
                              font=ctk.CTkFont(size=16),
                              text_color=self.colors["accent_red"])
        tagline.grid(row=1, column=0, padx=20, pady=(0, 40))
        
        # Module boxes
        modules_frame = ctk.CTkFrame(dashboard, fg_color=self.colors["bg_dark"])
        modules_frame.grid(row=2, column=0, sticky="ew", padx=20, pady=20)
        modules_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)
        
        # Create module cards
        button_names = list(self.buttons.keys())
        module_descriptions = [
            "Monitor running processes",
            "Detect service changes",
            "Monitor registry modifications",
            "Track scheduled tasks",
            "Detect file system changes", 
            "Monitor temporary files",
            "Track network connections"
        ]
        
        # Create module cards - 2 rows of 4
        for i, (name, desc) in enumerate(zip(button_names, module_descriptions)):
            row, col = divmod(i, 4)
            
            card = ctk.CTkFrame(modules_frame, fg_color=self.colors["highlight"], corner_radius=6)
            card.grid(row=row, column=col, padx=10, pady=10, sticky="nsew")
            
            card_title = ctk.CTkLabel(card, text=name, 
                                     font=ctk.CTkFont(size=14, weight="bold"),
                                     text_color=self.colors["text_gold"])
            card_title.grid(row=0, column=0, padx=10, pady=(10, 5), sticky="w")
            
            card_desc = ctk.CTkLabel(card, text=desc, 
                                    font=ctk.CTkFont(size=12),
                                    text_color="white")
            card_desc.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="w")
            
            # Make the entire card clickable
            card.bind("<Button-1>", lambda e, m=self.hunter_modules[name], n=name: self.show_module(m, n))
            card_title.bind("<Button-1>", lambda e, m=self.hunter_modules[name], n=name: self.show_module(m, n))
            card_desc.bind("<Button-1>", lambda e, m=self.hunter_modules[name], n=name: self.show_module(m, n))
    
    def show_module(self, module, name):
        """Show a specific module's content"""
        # Clean up the previous module if exists
        if self.module_cleanup:
            try:
                self.module_cleanup()
                print(f"Cleaned up previous module: {self.header_title.cget('text')}")
            except Exception as e:
                print(f"Error during module cleanup: {str(e)}")
                # Continue anyway - don't let cleanup failures prevent loading new modules
            self.module_cleanup = None
        
        # Clear the current content
        for widget in self.notebook_content.winfo_children():
            widget.destroy()
            
        # Update header
        self.header_title.configure(text=name)
        
        # Highlight the active button
        for btn_name, button in self.buttons.items():
            if btn_name == name:
                button.configure(fg_color=self.colors["highlight"])
            else:
                button.configure(fg_color=self.colors["bg_dark"])
        
        # Create content frame for the module
        module_frame = ctk.CTkFrame(self.notebook_content, fg_color=self.colors["bg_dark"])
        module_frame.grid(row=0, column=0, sticky="nsew")
        module_frame.grid_columnconfigure(0, weight=1)
        module_frame.grid_rowconfigure(1, weight=1)
        
        # Load the module's UI
        try:
            # Check if the module has a create_ui function
            if hasattr(module, 'create_ui'):
                # Store the cleanup function returned by create_ui
                # ADDED: Wrap in try/except to catch any initialization errors
                try:
                    self.module_cleanup = module.create_ui(module_frame, self.colors)
                    if not callable(self.module_cleanup):
                        print(f"Warning: Module {name} did not return a cleanup function")
                        self.module_cleanup = None
                except Exception as e:
                    print(f"ERROR initializing module {name}: {str(e)}")
                    # Show error in UI
                    error_label = ctk.CTkLabel(module_frame, text=f"Error initializing module: {str(e)}",
                                            font=ctk.CTkFont(size=14),
                                            text_color=self.colors["alert"])
                    error_label.pack(padx=20, pady=20)
                    self.module_cleanup = None
            else:
                # Fallback UI
                self.create_default_ui(module_frame, name)

            self.active_module = module

            # If monitoring is already on, begin watching this newly shown
            # hunter right away so the status light stays truthful.
            if self.monitoring:
                self._start_active_module()
        except Exception as e:
            error_label = ctk.CTkLabel(module_frame, text=f"Error loading module: {str(e)}",
                                    font=ctk.CTkFont(size=14),
                                    text_color=self.colors["alert"])
            error_label.pack(padx=20, pady=20)
            print(f"Error loading module {name}: {str(e)}") 

    def create_default_ui(self, parent_frame, module_name):
        """Create a default UI for modules that don't have their own UI function"""
        # Module title
        title = ctk.CTkLabel(parent_frame, text=module_name, 
                        font=ctk.CTkFont(size=20, weight="bold"),
                        text_color=self.colors["text_gold"])
        title.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")
            
        # Create a frame for output
        output_frame = ctk.CTkFrame(parent_frame, fg_color=self.colors["highlight"], corner_radius=6)
        output_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
        output_frame.grid_columnconfigure(0, weight=1)
        output_frame.grid_rowconfigure(0, weight=1)
           
        # Create a text widget for output
        output_text = ctk.CTkTextbox(output_frame, fg_color=self.colors["highlight"], 
            text_color="white", font=ctk.CTkFont(family="Consolas", size=12),
            activate_scrollbars=True)
        output_text.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
            
            # Insert some default text
        output_text.insert("1.0", f"{module_name} is ready for monitoring.\n\n")
        output_text.insert("end", "Start monitoring to see results here.\n")
        output_text.configure(state="disabled")
           
        # Save a reference to the output text widget for updates
        if hasattr(self.active_module, 'set_output'):
            self.active_module.set_output(output_text)
        
    def _start_active_module(self):
        """Begin monitoring on the currently displayed hunter (if any)."""
        if self.active_module and hasattr(self.active_module, "start"):
            try:
                self.active_module.start()
            except Exception as e:
                print(f"Error starting module: {e}")

    def _stop_active_module(self):
        """Stop monitoring on the currently displayed hunter (if any)."""
        if self.active_module and hasattr(self.active_module, "stop"):
            try:
                self.active_module.stop()
            except Exception as e:
                print(f"Error stopping module: {e}")

    def toggle_monitoring(self):
        """Toggle monitoring for the currently displayed hunter."""
        if not self.monitoring:
            # Start monitoring
            self.monitoring = True
            self.status_indicator.configure(text_color="#45b245")  # Green
            self.status_text.configure(text="Monitoring Active")
            self.control_button.configure(text="Stop Monitoring", fg_color=self.colors["alert"])

            # Begin watching the hunter that's currently on screen.
            self._start_active_module()

            # Start the poll loop in a separate thread.
            self.monitor_thread = threading.Thread(target=self.monitor_system, daemon=True)
            self.monitor_thread.start()
        else:
            # Stop monitoring
            self.monitoring = False
            self.status_indicator.configure(text_color=self.colors["accent_red"])
            self.status_text.configure(text="Monitoring Inactive")
            self.control_button.configure(text="Start Monitoring", fg_color=self.colors["accent_red"])

            # Stop watching the current hunter.
            self._stop_active_module()

    def monitor_system(self):
        """Poll the active hunter once per second while monitoring is on.

        Only the hunter currently on screen is ticked: its output is the only
        one visible, and running all seven at once would waste resources.
        Thread-based hunters do their work in their own threads (monitor() is
        a no-op for them); poll-based hunters do their diff here.
        """
        while self.monitoring:
            module = self.active_module
            if module is not None and hasattr(module, 'monitor'):
                try:
                    module.monitor()
                except Exception as e:
                    print(f"Error in monitor: {str(e)}")
            time.sleep(1)
    
if __name__ == "__main__":
    app = MalHunter()
    app.mainloop()